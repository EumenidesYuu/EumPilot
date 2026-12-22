"""One short-lived LangGraph per job. Large binary inputs stay outside the graph."""
from pathlib import Path
from time import perf_counter
from typing import TypedDict

from pydantic import ValidationError

from . import media, prompts, providers


class Result(TypedDict, total=False):
    storyboard: dict
    video_profile: str
    video_model: str
    cloud_task: str
    version: str
    vision: dict
    points: list[str]
    copy: dict
    quality: dict
    revisions: list[dict]
    trace: list[dict]
    warnings: list[str]
    prompts: list[dict]


class Production:
    def __init__(self, job, folder: Path, check, progress):
        self.request = job["request"]
        self.sample = self.request["sample"] and "纸袋" in self.request["name"]
        self.strategy = job["product"]["strategy"]
        self.context = prompts.brief(self.request, self.strategy)
        self.folder = folder
        self.source = folder / "source.jpg"
        self.check = check
        self.progress = progress
        self.config = providers.capabilities()
        self.ds = self.request["mode"] in ("deepseek","director","ds35")
        if self.ds:
            self.config["text"] = (providers.ds_pair() or ('','DeepSeek'))[1]
        self.online = self.request["mode"] in ("hybrid","cloud")
        self.cloud_media = self.request["mode"] == "cloud"
        self.trace = []
        self.warnings = []
        self.messages = []

    def _record(self, stage, model, start, usage=None):
        self.trace.append(dict(stage=stage, model=model, ms=round((perf_counter()-start)*1000),
                               usage=usage or {}))

    def _local(self, stage, model, func, *args):
        self.check()
        start = perf_counter()
        result = func(*args)
        self._record(stage, model, start)
        return result

    def _model(self, stage, kind, message, schema=None, target=None):
        system, prompt = message
        if self.request.get('baseline34'):
            if kind == 'text':
                system += '从买家的选购疑问切入，优先核对规格，再用可证实的细节回答，避免泛泛称赞。'
            elif kind == 'image':
                prompt += '优先展现商品边缘、结构与开合细节，留出下方文案区域。'
            elif kind == 'video':
                prompt += '先展示整体再轻推至结构细节，最后稳定定格，不改变商品。'
        self.messages.append(dict(stage=stage, system=system, prompt=prompt))
        if not ((self.online or (self.ds and kind=="text")) if schema else self.cloud_media):
            return None
        self.check()
        start = perf_counter()
        usage = {}
        try:
            if schema:
                data, usage = providers.ds_chat(system,prompt) if self.ds else providers.chat(system, prompt, self.source if kind == "vision" else None)
                out = schema.model_validate(data).model_dump()
            else:
                generate = providers.generate_image if kind == "image" else providers.generate_video
                generate(prompt, self.source, target, self.check)
                out = target
            self._record(stage, self.config[kind], start, usage)
            return out
        except (providers.ProviderError, ValidationError) as exc:
            why = str(exc) if isinstance(exc, providers.ProviderError) else "模型输出未通过结构校验。"
            self._record(stage, self.config[kind] + "（未采用）", start, usage)
            self.warnings.append(f"{stage}已切换本机。{why}")
            return None

    def see(self, state):
        measured = self._local("画面测量", "Pillow", media.inspect_image, self.source)
        scene = self._model("商品识图", "vision", prompts.vision(self.request), prompts.Scene)
        if scene:
            measured.update(scene)
            if not scene["matches"]:
                self.warnings.append("图片与品名可能不符，已排除图中卖点，请人工核对。")
        elif self.request["sample"]:
            measured.update(matches="牛皮纸袋" in self.request["name"],
                            description="内置牛皮纸袋插画，使用预标注品类，未执行视觉推理。",
                            origin="demo_label")
        else:
            from .local_vision import classify
            guess = self._local("本机分类", "CLIP ViT-B/32 · ONNX", classify, self.source)
            if guess:
                measured["classification"] = guess
                category = guess["category"]
                label = f"CLIP 候选品类为{category}。" if guess["confident"] else "CLIP 未能可靠区分候选品类。"
                measured["description"] = measured["description"].split("本地只分析")[0] + label + "请核对实物和规格。"
                if guess["confident"]:
                    measured["matches"] = category in self.request["name"]
            else:
                self.warnings.append("本机分类模型不可用，已保留颜色与构图测量。")
        return {"vision": measured}

    def extract(self, state):
        scene = state["vision"]
        result = self._model("卖点提炼", "text", prompts.selling(self.context, scene), prompts.SellingPoints)
        points = result["points"] if result else self._local(
            "卖点提炼", "本机商品资料", prompts.local_points, self.request, scene, self.sample)
        if result:
            probe = prompts.assess(self.request, scene, points, dict(title="", body="", cta=""), self.strategy)
            if any(not c['passed'] and c['name']=='数值与属性' for c in probe['checks']):
                self.warnings.append("卖点含未经确认的属性，改用本机商品资料。")
                points = prompts.local_points(self.request, scene, self.sample)
        return {"points": points}

    def write(self, state):
        failed = [c["note"] for c in state.get("quality", {}).get("checks", [])
                  if not c["passed"] and c["name"] != "图文核对"]
        stage = "文案修订" if failed else "渠道文案"
        result = self._model(stage, "text", prompts.writing(self.context, state["points"], failed), prompts.Copy)
        copy = result or self._local(stage, "本机模板", prompts.local_copy, self.request, state["points"],
                                     self.sample, self.strategy)
        revisions = state.get("revisions", [])
        if failed:
            revisions = [{"copy": state["copy"], "quality": state["quality"]}]
        return {"copy": copy, "revisions": revisions}

    def evaluate(self, state):
        quality = self._local("质量复核", "本机规则", prompts.assess, self.request, state["vision"],
                              state["points"], state["copy"], self.strategy)
        return {"quality": quality}

    def after_review(self, state):
        # A missing VLM match cannot be fixed by rewriting the text.
        if (self.online or self.ds) and not state["revisions"] and any(
            not x["passed"] and x["name"] != "图文核对" for x in state["quality"]["checks"]
        ):
            return "revise"
        return "poster"

    def poster(self, state):
        prompt = prompts.visual(self.request, False)
        background = self._model("海报底图", "image", ("", prompt), target=self.folder / "background.png")
        self._local("海报排版", "Pillow", media.poster, background or self.source,
                    self.folder / "poster.png", state["copy"], state["points"])
        return {}

    def video(self, state):
        target = self.folder / "video.mp4"
        smooth=self.request.get('quality')=='smooth'
        def local_video(prompt,board):
            from . import fastwan35
            profile='原生 16 fps · 运动补帧 32 fps' if smooth else '预览 10 fps'
            current=dict(state,storyboard=board,video_profile=profile,
                         video_model=fastwan35.MODEL,trace=self.trace,prompts=self.messages)
            def progress(label,percent):self.progress(label,percent,current)
            progress('本机扩散生成',81)
            args=(prompt,self.source,target,self.check)
            if smooth:args+= (True,progress)
            self._local('图生视频',fastwan35.MODEL,fastwan35.render,*args)
            return dict(storyboard=board,video_model=fastwan35.MODEL,video_profile=profile)
        if self.request['mode']=='offline35':
            from . import fastwan35
            board=dict(script=state['copy']['title'],opening='展示原图商品全貌和材质',
                       motion='镜头向右小幅环绕，柔光扫过表面',closing='镜头缓缓靠近，主体居中定格')
            prompt=('Cinematic realistic product commercial. The product remains stationary. '
                    'The camera smoothly arcs right around the product, revealing subtle parallax and side details. '
                    'Soft natural light moves across its surface. Slow push in to a steady centered close-up. '
                    'Preserve the exact product, its color and shape throughout. No people or text.')
            if self.sample:prompt='A single kraft paper gift bag with two rope handles. '+prompt
            self.messages.append(dict(stage='图生视频',system='本机镜头模板',prompt=prompt))
            return local_video(prompt,board)
        if self.request['mode'] in ('director','ds35'):
            start=perf_counter()
            system,brief=prompts.direct(self.context,state['points'])
            schema=prompts.Storyboard
            if smooth and self.request['mode']=='ds35':
                schema=prompts.SmoothBoard
                system=system.replace('四个字段均为简体中文字符串','前四个字段均为简体中文字符串')
                system+='第五个字段 camera_prompt 必填，用纯 ASCII 英语写 60 至 95 词首帧图生视频提示词。按上述三阶段描述商品外观、连续清晰的镜头位移和光影。不得新增商品、人物、文字或转场。'
            self.messages.append(dict(stage='导演脚本',system=system,prompt=brief))
            data,usage=providers.ds_chat(system,brief)
            try:board=schema.model_validate(data).model_dump()
            except ValidationError:raise providers.ProviderError('脚本结构校验失败，未提交视频。') from None
            self._record('导演脚本',self.config['text'],start,usage)
            prompt=('一镜到底的真实商品摄影。'+board['opening']+' 接着，'+board['motion']+
                    ' 最后，'+board['closing']+' 保留参考图商品外观、颜色、数量和比例。无变形，无新增物品，无人物，无字幕或水印。')
            prompt=board.pop('camera_prompt',prompt)
            self.messages.append(dict(stage='图生视频',system='',prompt=prompt))
            if self.request['mode']=='ds35':
                from . import fastwan35
                return local_video(prompt,board)
            result=dict(storyboard=board,video_model=self.config['video'])
            def save(task):
                result['cloud_task']=task
                self.progress('等待万相生成',86,dict(state,**result,trace=self.trace,prompts=self.messages))
            self.check()
            start=perf_counter()
            self.progress('提交视频',82,dict(state,**result,trace=self.trace,prompts=self.messages))
            providers.generate_video(prompt,self.source,target,self.check,submitted=save)
            self._record('图生视频',self.config['video'],start)
            return result
        prompt = prompts.visual(self.request, True)
        if not self._model("图生视频", "video", ("", prompt), target=target):
            self._local("分镜短片", "Pillow + FFmpeg", media.video, self.source, target,
                        state["copy"], state["points"], self.check)
        return {}

    def run(self):
        # Keep heavy dependencies off the desktop landing-page startup path.
        from langgraph.graph import END, START, StateGraph
        from langsmith import tracing_context

        def node(label, percent, operation):
            def execute(state):
                self.check()
                self.progress(label, percent, state)
                delta = operation(state)
                self.check()
                return dict(delta, trace=list(self.trace), warnings=list(self.warnings),
                            prompts=list(self.messages))
            return execute

        graph = StateGraph(Result)
        for name, label, percent, operation in [
            ("see", "理解商品图", 8, self.see), ("extract", "提炼卖点", 20, self.extract),
            ("write", "撰写渠道文案", 34, self.write), ("review", "复核文案", 44, self.evaluate),
            ("revise", "根据复核意见修订", 50, self.write), ("recheck", "复核修订稿", 56, self.evaluate),
            ("poster", "制作商品海报", 63, self.poster), ("video", "生成商品视频", 80, self.video),
        ]:
            graph.add_node(name, node(label, percent, operation))
        graph.add_edge(START, "see")
        graph.add_edge("see", "extract")
        graph.add_edge("extract", "write")
        graph.add_edge("write", "review")
        graph.add_conditional_edges("review", self.after_review, ["revise", "poster"])
        graph.add_edge("revise", "recheck")
        graph.add_edge("recheck", "poster")
        graph.add_edge("poster", "video" if self.request["video"] else END)
        graph.add_edge("video", END)
        with tracing_context(enabled=False):
            return graph.compile().invoke({"version": prompts.VERSION + ("-guide" if self.request.get("baseline34") else ""), "trace": [], "prompts": [],
                                           "warnings": [], "revisions": []})
