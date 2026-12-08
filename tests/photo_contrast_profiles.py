"""Research-only contrast candidates. No model change or automatic promotion."""
import numpy as np


def variants(bgr):
    """Return bounded, shape-preserving candidates on a BGR uint8 crop."""
    if not isinstance(bgr,np.ndarray) or bgr.dtype!=np.uint8 or bgr.ndim!=3 or bgr.shape[2]!=3 or not 0<bgr.shape[0]*bgr.shape[1]<=4_000_000:
        raise ValueError('Invalid crop')
    x=bgr.astype(np.uint16)
    gray=((29*x[:,:,0]+150*x[:,:,1]+77*x[:,:,2]+128)>>8).astype(np.uint8)
    hist=np.bincount(gray.ravel(),minlength=256).cumsum()
    n=gray.size
    lo=int(np.searchsorted(hist,max(1,(n*3+99)//100)))
    hi=int(np.searchsorted(hist,max(1,(n*97+99)//100)))
    span=hi-lo
    # Do not amplify nearly uniform patches or dark backgrounds, or modify already strong crops.
    if span<24 or hi<160 or (span>=200 and hi>=240):
        return {'raw':bgr,'color_levels':bgr,'gray_levels':bgr}
    gain=min(2.0,225.0/span)
    lut=np.clip(np.rint((np.arange(256,dtype=np.float64)-hi)*gain+245),0,255).astype(np.uint8)
    return {'raw':bgr,'color_levels':lut[bgr],'gray_levels':np.repeat(lut[gray][:,:,None],3,axis=2)}


def selftest():
    rng=np.random.default_rng(2078)
    for k in range(500):
        a=rng.integers(0,256,size=(1+k%31,1+k%67,3),dtype=np.uint8)
        before=a.copy();v=variants(a);w=variants(a)
        assert tuple(v)==('raw','color_levels','gray_levels') and np.array_equal(a,before)
        for name,img in v.items():
            assert img.shape==a.shape and img.dtype==np.uint8 and np.array_equal(img,w[name])
    for shade in (0,127,210,255):
        a=np.full((40,80,3),shade,dtype=np.uint8)
        assert all(np.array_equal(a,v) for v in variants(a).values())
    pale=np.full((40,80,3),230,dtype=np.uint8);pale[:,20:40,:]=190
    out=variants(pale)
    assert int(out['color_levels'][0,0,0])-int(out['color_levels'][0,20,0])==80
    assert np.array_equal(out['gray_levels'][:,:,0],out['gray_levels'][:,:,2])
    strong=np.full((40,80,3),255,dtype=np.uint8);strong[:,20:40,:]=0
    assert all(np.array_equal(strong,v) for v in variants(strong).values())
    for bad in (None,np.zeros((0,4,3),dtype=np.uint8),np.zeros((2,4),dtype=np.uint8),np.zeros((2,4,3)),np.zeros((2001,2000,3),dtype=np.uint8)):
        try:variants(bad)
        except ValueError:pass
        else:raise AssertionError('Invalid crop accepted')
    print('PASS: 500 randomized contrast fixtures, 4 uniform no-ops, faded and strong ink, 5 invalid inputs')


if __name__=='__main__':selftest()
