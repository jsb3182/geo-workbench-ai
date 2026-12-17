"""OpenMausBot에 공개하는 두 가지 읽기 전용 GIS 질문 해석 도구."""
import os
import re

ROUTE = "gis_route_conditions"
PARCEL = "gis_parcel_conditions"
UNITS = re.compile(r"([0-9]{1,7}) *(제곱미터|㎡|m²|km|킬로미터|m|미터)(?![a-z²㎡])", re.I)


def parse_question(arguments):
    if not isinstance(arguments, dict) or set(arguments) != {"question"}:
        raise ValueError
    text = arguments["question"]
    if not isinstance(text, str) or not 1 <= len(text) <= 160:
        raise ValueError
    # 자연어 질문과 거리·면적만 받는다. 좌표, 지번, 파일 경로, 토큰은 입력하지 않는다.
    if (not re.fullmatch(r"[가-힣a-zA-Z0-9 ㎡²?!.]+", text) or not re.search("[가-힣]", text)
            or re.search(r"[0-9]", UNITS.sub("", text)) or re.search(r"\d\.\d|[a-zA-Z]{16}", text)):
        raise ValueError
    return text.strip()


def load_model():
    # 등록 검사에서는 GPU와 외장 디스크에 접근하지 않는다.
    from generate import ROOT
    from route_chat import SPATIAL_TAG, load_inference
    from train_lora import model_output
    cache = ROOT / "cache"
    for folder in (ROOT, cache, ROOT / "outputs"):
        if not folder.is_dir() or folder.resolve() != folder or (folder / ".git").exists():
            raise OSError
    os.environ.update(HF_HOME=str(cache), HF_HUB_CACHE=str(cache / "hub"),
                      HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      HF_HUB_DISABLE_IMPLICIT_TOKEN="1", HF_HUB_DISABLE_PROGRESS_BARS="1",
                      TOKENIZERS_PARALLELISM="false", TRANSFORMERS_VERBOSITY="error")
    has_spatial = (model_output(SPATIAL_TAG) / "adapter" / "adapter_model.safetensors").is_file()
    infer = load_inference()

    def predict(question, *, spatial):
        if spatial and not has_spatial:
            raise RuntimeError
        return infer(question, spatial=spatial)

    return predict


def span(text, place, start=0):
    if not re.fullmatch("[가-힣a-zA-Z ]{2,50}", place) or not place.strip():
        raise ValueError
    i = text.index(place, start)
    return [i, i + len(place)]


def parcel_conditions(question, args):
    from route_chat import validate_spatial
    validate_spatial(question, {"tool": "parcels", "arguments": args})
    result = {key: args[key] for key in ("scope", "metric", "radius", "relation", "min", "max") if key in args}
    if "place" in args:
        result["place_span"] = span(question, args["place"])
    # 모델이 질문에 없는 반경이나 면적을 제시하면 재확인을 요청한다.
    distances, areas = [], []
    for number, unit in UNITS.findall(question):
        if unit.lower() in ("제곱미터", "㎡", "m²"):
            areas.append(int(number))
        else:
            distances.append(int(number) * (1000 if unit.lower() in ("km", "킬로미터") else 1))
    if distances != ([args["radius"]] if "radius" in args else []):
        raise ValueError
    if areas != [args[k] for k in ("min", "max") if k in args]:
        raise ValueError
    if "min" in args and "이상" not in question or "max" in args and "이하" not in question:
        raise ValueError
    return result


class Conditions:
    def __init__(self):
        self.infer = None

    def run(self, name, question, cancelled=lambda: False):
        from route_chat import TAG, SPATIAL_TAG, validate_result
        if name not in (ROUTE, PARCEL):
            raise ValueError
        if self.infer is None:
            try:
                self.infer = load_model()
            except ValueError as error:
                raise RuntimeError from error
        if cancelled():
            raise InterruptedError
        spatial = name == PARCEL
        args = self.infer(question, spatial=spatial)
        if spatial:
            result = parcel_conditions(question, args)
        else:
            validate_result(question, {"tool": "shortest_path", "arguments": args})
            if args["origin"] == args["destination"]:
                raise ValueError
            origin = span(question, args["origin"])
            destination = span(question, args["destination"], origin[1])
            result = dict(origin_span=origin, destination_span=destination)
        return dict(intent="parcels" if spatial else "shortest_path", adapter=SPATIAL_TAG if spatial else TAG,
                    arguments=result, requires_confirmation=True, calculated=False)
