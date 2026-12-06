"""Contract tests for the pinned PP-OCRv6 RapidOCR adapter; no weights/network."""
import io
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from run_visual_ink_pilot import rapidocr_engine


def png():
    out=io.BytesIO()
    Image.new("RGB",(5,4),(255,0,0)).save(out,format="PNG")
    return out.getvalue()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        model=Path(tmp)/"inference.onnx"
        model.write_bytes(b"x"*1_000_001)
        calls=[]
        models=[]
        class FakeRapidOCR:
            def __init__(self,params):
                calls.append(("config",params))
                self.text_rec=None
                models.append(self)
            def _load_rec_model(self):
                calls.append(("load_rec",))
                self.text_rec=types.SimpleNamespace(rec_image_shape=[3,48,640],resize_norm_img=lambda img,ratio:(img,ratio))
            def __call__(self,image):
                assert self.text_rec is not None, "lazy recognition model was not initialized"
                calls.append(("image",image.shape,image.dtype,image[0,0].tolist()))
                return types.SimpleNamespace(txts=("ёж",),scores=(0.99,))
        fake=types.ModuleType("rapidocr")
        fake.RapidOCR=FakeRapidOCR
        with patch.dict(sys.modules,{"rapidocr":fake}):
            recognize=rapidocr_engine(model)
            assert recognize(png(),"ru")=="ёж"
            assert calls[0][1]["Global.use_det"] is False
            assert calls[0][1]["Global.use_cls"] is False
            assert calls[0][1]["Rec.model_path"]==str(model.resolve())
            assert calls[0][1]["Rec.rec_img_shape"]==[3,48,640]
            assert calls[0][1]["EngineConfig.onnxruntime.intra_op_num_threads"]==2
            assert calls[0][1]["EngineConfig.onnxruntime.inter_op_num_threads"]==1
            assert models[0].text_rec.rec_image_shape==[3,48,48]
            assert models[0].text_rec.resize_norm_img(None,2.0)==(None,max(640/48,3.0))
            assert calls[1]==("load_rec",)
            assert calls[2][1:]==((4,5,3),__import__("numpy").uint8,[0,0,255])
            try:recognize(png(),"en")
            except ValueError:pass
            else:raise AssertionError("Non-Russian input accepted")
        class BadRapidOCR:
            def __init__(self,params):self.text_rec=None
            def _load_rec_model(self):
                self.text_rec=types.SimpleNamespace(rec_image_shape=[3,48,640],resize_norm_img=lambda img,ratio:(img,ratio))
            def __call__(self,image):
                assert self.text_rec is not None
                return types.SimpleNamespace(txts=(),scores=())
        fake.RapidOCR=BadRapidOCR
        with patch.dict(sys.modules,{"rapidocr":fake}):
            try:rapidocr_engine(model)(png(),"ru")
            except RuntimeError:pass
            else:raise AssertionError("Empty inference result accepted")
        try:rapidocr_engine(Path(tmp)/"missing.onnx")
        except ValueError:pass
        else:raise AssertionError("Missing model accepted")
    print("PASS: RapidOCR config, BGR conversion, Russian-only guard, output validation and missing-model refusal")


if __name__=="__main__":main()
