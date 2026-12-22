"""Local, single-GPU FastWan generation. No hosted fallback."""
from pathlib import Path
import subprocess,threading,time,tempfile,re
import imageio_ffmpeg
from PIL import Image
from .providers import ProviderError

ROOT=Path(__file__).resolve().parents[3]/'work/wan35'
GPU=threading.Lock()
MODEL='FastWan 2.2 TI2V 5B · Q6_K'
FILES={'wan.gguf':4210247200,'text.gguf':2858489696,'vae.safetensors':1409400960}

def ready():
    try:
        return (ROOT/'bin/sd-cli.exe').is_file() and (ROOT/'verified').is_file() and all(
            (ROOT/name).stat().st_size==size for name,size in FILES.items())
    except OSError:return False

def decode_progress(raw):
    # Only parse the video decoder progress, not the earlier tensor load counters.
    if b'sample completed in' not in raw:return None
    matches=re.findall(rb'\|\s*(\d+)/(\d+)\s*-\s*[\d.]+(?:s/it|it/s)',raw.rsplit(b'sample completed in',1)[1])
    if not matches:return None
    done,total=map(int,matches[-1])
    if 0<done<=total:return f'视频解码 · {done}/{total}',85+9*done//total

def process(args,check,folder,seconds,progress=None):
    with (folder/'render.log').open('ab') as log:
        with subprocess.Popen(args,cwd=folder,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as child:
            try:
                last=None
                deadline=time.monotonic()+seconds
                while child.poll() is None:
                    check()
                    if progress:
                        with (folder/'render.log').open('rb') as f:
                            f.seek(max(0,f.seek(0,2)-65536))
                            status=decode_progress(f.read())
                        if status and status!=last:
                            progress(*status)
                            last=status
                    if time.monotonic()>deadline:raise ProviderError('本地视频制作超时，请检查显存和设备负载。')
                    time.sleep(.4)
                if child.returncode:raise ProviderError('本地视频模型运行失败，请核对显卡驱动、内存和工作目录日志。')
            finally:
                if child.poll() is None:child.kill()

def render(prompt,source,target,check,quality=False,progress=None):
    if not ready():raise ProviderError('尚未安装或校验本地图生视频模型。')
    while not GPU.acquire(timeout=.5):check()
    try:
        check()
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            folder=Path(tmp)
            with Image.open(source) as im:
                if im.height==im.width:w,h=320,320
                elif im.height>im.width:w,h=256,384
                else:w,h=384,256
                if quality:
                    if im.height==im.width:w,h=448,448
                    elif im.height>im.width:w,h=384,576
                    else:w,h=576,384
                fit=min(w/im.width,h/im.height)
                size=(max(1,round(im.width*fit)),max(1,round(im.height*fit)))
                frame=Image.new('RGB',(w,h),im.getpixel((0,0)))
                frame.paste(im.resize(size,Image.Resampling.LANCZOS),((w-size[0])//2,(h-size[1])//2))
                frame.save(folder/'first.png')
            try:
                process([str(ROOT/'bin/sd-cli.exe'),'-M','vid_gen','--diffusion-model',str(ROOT/'wan.gguf'),
                    '--vae',str(ROOT/'vae.safetensors'),'--t5xxl',str(ROOT/'text.gguf'),'-i','first.png',
                    '-p',prompt,'--sampling-method','lcm','--steps','3','--cfg-scale','1','--sigmas','1,0.757,0.522,0',
                    '-W',str(w),'-H',str(h),'--video-frames','81' if quality else '49','--fps','16' if quality else '10','--vae-tiling','--vae-tile-size','256x256',
                    '--flash-attn','off,diffusion=on','--offload-to-cpu','--max-vram','4','--mmap',
                    '-t','4','-o','clip.avi','-s','1024'],check,folder,2400 if quality else 1200,progress)
                if quality:
                    if progress:progress('原生视频转码与运动补帧',95)
                    process([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-nostdin','-i','clip.avi','-an',
                        '-c:v','libx264','-crf','12','-pix_fmt','yuv420p','-movflags','+faststart','native.mp4'],check,folder,180)
                    (folder/'native.mp4').replace(target.parent/'native.mp4')
                process([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-nostdin','-i','clip.avi','-an',
                    *(['-vf','tpad=stop_mode=clone:stop=2,minterpolate=fps=32:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,unsharp=5:5:0.35:3:3:0','-frames:v','160'] if quality else []),
                    '-c:v','libx264','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart','video.mp4'],check,folder,240)
                check()
                (folder/'video.mp4').replace(target)
            except ProviderError:
                if (folder/'render.log').exists():(folder/'render.log').replace(target.parent/'render.log')
                raise
    finally:GPU.release()
