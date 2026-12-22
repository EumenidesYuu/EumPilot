"""Beijing DashScope adapter. Retry only reads, never resubmit billable work."""
import base64
import io
import json
import os
import re
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from PIL import Image

_BASE = 'https://dashscope.aliyuncs.com'
_MODELS = dict(vision='qwen3-vl-flash', text='qwen-flash',
               image='qwen-image-2.1-turbo', video='wan2.6-i2v-flash')
_POLL_SECONDS = 15
_MAX_WAIT = 600
_LIMITS = {'image': 16 * 1024**2, 'video': 48 * 1024**2}
Check = Callable[[], None]


class ProviderError(RuntimeError):
    """Safe to display. Do not expose request data, signed URLs or upstream messages."""


class _Transient(ProviderError):
    pass


def capabilities() -> dict:
    return dict(available=bool(os.getenv('DASHSCOPE_API_KEY', '').strip()), **{
        role: os.getenv(f'CREATIVE_{role.upper()}_MODEL', '').strip() or default
        for role, default in _MODELS.items()
    })


def _image_data(path: Path, *, video=False) -> str:
    # App passes a normalized, metadata-free image. Inspect the format, not the name.
    try:
        if path.stat().st_size > 10 * 1024**2:
            raise ProviderError('请使用 10 MB 以内的商品图。')
        data = path.read_bytes()
        with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
            if video and (min(image.size) < 240 or max(image.size) > 8000):
                raise ProviderError('云端视频首帧宽高需在 240 至 8000 像素之间。')
            mime = Image.MIME[image.format]
            image.verify()
    except (OSError, ValueError, KeyError, SyntaxError, EOFError, Image.DecompressionBombError):
        raise ProviderError('无法读取商品图，请重新上传。') from None
    return f'data:{mime};base64,' + base64.b64encode(data).decode('ascii')


@contextmanager
def _network():
    try:
        yield
    except httpx.TimeoutException:
        raise _Transient('百炼接口超时，请先核对云端任务状态。') from None
    except httpx.HTTPError:
        raise _Transient('百炼连接中断，请检查网络或代理设置。') from None
    except (httpx.InvalidURL, UnicodeError):
        raise ProviderError('百炼地址或密钥格式错误。') from None


def _client():
    try:
        return httpx.Client()
    except (OSError, ValueError, httpx.InvalidURL, httpx.HTTPError):
        raise ProviderError('网络初始化失败，请检查代理和证书配置。') from None


def _request(client, path, body=None, *, asynchronous=False, timeout=45) -> dict:
    key = os.getenv('DASHSCOPE_API_KEY', '').strip()
    if not key:
        raise ProviderError('未配置 DASHSCOPE_API_KEY，请配置北京地域的百炼密钥。')
    headers = {'Authorization': 'Bearer ' + key}
    if asynchronous:
        headers['X-DashScope-Async'] = 'enable'
    with _network():
        response = client.request('GET' if body is None else 'POST', _BASE + path,
                                  headers=headers, json=body, timeout=httpx.Timeout(timeout, connect=10))
    status = response.status_code
    if status == 429 or status >= 500:
        raise _Transient(f'百炼繁忙或额度受限（HTTP {status}），请稍后核对。')
    if not response.is_success:
        if status==400 and asynchronous:
            try:code=response.json().get('code','')
            except ValueError:code=''
            if code=='Arrearage':
                raise ProviderError('百炼账户欠费，请选择本机 FastWan 或本机制作。')
            if isinstance(code,str) and re.fullmatch('[a-zA-Z0-9._-]{1,60}',code):
                raise ProviderError('百炼拒绝请求（HTTP 400） · '+code)
        reason = {
            400: '请检查模型参数和输入内容',
            401: '请检查北京地域的 API Key',
            402: '请检查账户余额',
            403: '请检查模型权限和账户状态',
            404: '请检查模型名称或任务是否已过期',
        }.get(status, '请检查模型配置')
        raise ProviderError(f'百炼请求失败（HTTP {status}），{reason}。')
    return _json_object(response.content)


def _json_object(raw) -> dict:
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
    except (ValueError, TypeError, RecursionError):
        pass
    raise ProviderError('百炼返回的结果不是有效的 JSON 对象。')


def _field(payload, *keys) -> str:
    try:
        for key in keys:
            payload = payload[key]
        if isinstance(payload, str) and payload:
            return payload
    except (IndexError, KeyError, TypeError):
        pass
    raise ProviderError('百炼响应缺少必要字段，请检查模型和输入内容。')


def chat(system: str, prompt: str, image: Path | None = None) -> tuple[dict, dict]:
    content = prompt
    if image is not None:
        content = [{'type': 'image_url', 'image_url': {'url': _image_data(image)}},
                   {'type': 'text', 'text': prompt}]
    request = {
        'model': capabilities()['vision' if image is not None else 'text'],
        'messages': [{'role': 'system', 'content': system + '\n仅输出一个 JSON 对象。'},
                     {'role': 'user', 'content': content}],
        'enable_thinking': False,
        'response_format': {'type': 'json_object'},
        'max_tokens': 1600,
        'temperature': 0.2 if image is not None else 0.55,
    }
    with _client() as client:
        result = _request(client, '/compatible-mode/v1/chat/completions', request)
    answer = _json_object(_field(result, 'choices', 0, 'message', 'content'))
    usage = result.get('usage')
    counts = ('prompt_tokens', 'completion_tokens', 'total_tokens')
    return answer, {k: usage[k] for k in counts if isinstance(usage, dict)
                    and type(usage.get(k)) is int and usage[k] >= 0}


def _download(client, url: str, kind: str, target: Path, check: Check):
    # No bearer token on OSS requests. Do not follow redirects to arbitrary hosts.
    check()
    with _network():
        parsed = httpx.URL(url)
        if (parsed.scheme != 'https' or parsed.userinfo or parsed.port is not None or
                not re.fullmatch(r'[a-z0-9-]+\.oss-[a-z0-9-]+\.aliyuncs\.com', parsed.host)):
            raise ProviderError('百炼未返回可信的 OSS 素材地址。')
        data = bytearray()
        with client.stream('GET', parsed, follow_redirects=False, timeout=30) as response:
            if response.status_code != 200:
                raise ProviderError('素材下载失败，请检查网络或临时链接有效期。')
            for chunk in response.iter_bytes(128 * 1024):
                check()
                if len(data) + len(chunk) > _LIMITS[kind]:
                    raise ProviderError('云端素材超过本地大小限制。')
                data.extend(chunk)
    check()
    if kind == 'image':
        try:
            with Image.open(io.BytesIO(data), formats=['PNG', 'JPEG', 'WEBP']) as img:
                if img.width * img.height > 4096**2:
                    raise ValueError
                img.load()
        except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
            raise ProviderError('云端图片格式异常或已损坏。') from None
    elif len(data) < 32 or data[4:8] != b'ftyp' or b'mdat' not in data or b'moov' not in data:
        raise ProviderError('云端视频不是有效的 MP4 文件。')
    try:
        with TemporaryDirectory(dir=target.parent) as tmp:
            path = Path(tmp) / 'result'
            path.write_bytes(data)
            path.replace(target)
    except OSError:
        raise ProviderError('素材保存失败，请检查磁盘空间及目录权限。') from None


def generate_image(prompt: str, image: Path, target: Path, check: Check) -> None:
    check()
    content = [{'image': _image_data(image)}, {'text': prompt}]
    request = {
        'model': capabilities()['image'],
        'input': {'messages': [{'role': 'user', 'content': content}]},
        'parameters': {'n': 1, 'size': '1024*1024', 'prompt_extend': False},
    }
    with _client() as client:
        result = _request(client, '/api/v1/services/aigc/multimodal-generation/generation',
                          request, timeout=180)
        url = _field(result, 'output', 'choices', 0, 'message', 'content', 0, 'image')
        _download(client, url, 'image', target, check)


def generate_video(prompt: str, image: Path, target: Path, check: Check, submitted=None) -> None:
    """A cancelled local poll cannot stop a task already accepted by DashScope."""
    check()
    model = capabilities()['video']
    params = {'duration': 5, 'resolution': '720P', 'prompt_extend': False}
    if model == 'wan2.6-i2v-flash':
        params['audio'] = False
    request = {'model': model, 'input': {'prompt': prompt, 'img_url': _image_data(image, video=True)},
               'parameters': params}
    with _client() as client:
        result = _request(client, '/api/v1/services/aigc/video-generation/video-synthesis',
                          request, asynchronous=True)
        task = _field(result, 'output', 'task_id')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', task):
            raise ProviderError('百炼视频任务编号异常。')
        if submitted:submitted(task)
        deadline = time.monotonic() + _MAX_WAIT
        failures = 0
        while time.monotonic() < deadline:
            for _ in range(_POLL_SECONDS):
                check()
                time.sleep(1)
            check()
            try:
                result = _request(client, '/api/v1/tasks/' + task, timeout=15)
                failures = 0
            except _Transient:
                failures += 1
                if failures >= 3:
                    raise
                continue
            status = _field(result, 'output', 'task_status')
            if status == 'SUCCEEDED':
                url = _field(result, 'output', 'video_url')
                _download(client, url, 'video', target, check)
                return
            if status not in {'PENDING', 'RUNNING'}:
                raise ProviderError('百炼视频未生成，请在百炼控制台核对任务与输入素材。')
    raise ProviderError('视频等待超时，云端可能仍在运行，请先核对再重试。')


def ds_pair():
    if not os.getenv("OP21_SERVER"):
        return None
    from service.deepseek import credentials
    return credentials()

def ds_chat(system, prompt):
    import httpx
    from service.deepseek import URL
    try:
        token, model = ds_pair()
        body = dict(model=model, messages=[dict(role="system", content=system),
                    dict(role="user", content=prompt)], response_format={"type":"json_object"},
                    max_tokens=1600, temperature=0.4)
        if 'flash' in model:
            body['thinking'] = {'type':'disabled'}
        with httpx.Client(timeout=35, follow_redirects=False) as client:
            response = client.post(URL, headers={"Authorization":"Bearer "+token}, json=body)
            response.raise_for_status()
            data=response.json()
        obj=_json_object(data["choices"][0]["message"]["content"])
        return obj, {k:v for k,v in data.get('usage',{}).items()
                     if k in ('completion_tokens','prompt_tokens','total_tokens') and type(v) is int}
    except Exception:
        raise ProviderError('DeepSeek 文案调用未完成。') from None
