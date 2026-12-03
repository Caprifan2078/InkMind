"""Run with CPU PyTorch; fixture checks do not claim model quality."""
import torch
from train_ink_ctc import augment_features, score_transcripts
def main():
    rows=[dict(text="Привет мир",writer_id="one"),dict(text="текст",writer_id="two"),dict(text="слово",writer_id="two")]
    report=score_transcripts(rows,["привет мир","текс",""])
    assert report["exact_correct"]==1 and report["reference_words"]==4 and report["word_errors"]==2
    assert report["wer"]==.5 and report["macro_writer_exact_accuracy"]==.5
    assert report["per_writer"]["two"]["wer"]==1
    try:score_transcripts(rows,["привет"])
    except ValueError:pass
    else:raise AssertionError("Missing predictions accepted")
    torch.manual_seed(2718)
    x=torch.rand(512,32,8);y=augment_features(x)
    zero=(y[:,:,4]==0).all(dim=1)
    assert 60<int(zero.sum())<150
    assert torch.equal(y[~zero,:,4],x[~zero,:,4])
    assert torch.equal(y[:,:,5:],x[:,:,5:])
    assert not (x[:,:,4]==0).all(dim=1).any()
    print("PASS: missing-time augmentation, exact/CER/WER and independent writer metrics")
if __name__=="__main__":main()
