from pathlib import Path
import tempfile
import numpy as np
import world,voxy_bake

def test_cache():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'mountain'
        def read(x,z,w,h):
            return np.full((h+4,w+4),420),np.full((h,w),24),None
        world.regions(root,64,64,read,-2032,-2033,lambda *a:None,target='26.3')
        env,mods=voxy_bake.dependencies()
        mods.extend([Path('../NabsVoxyHeightCompat-26.3/build/libs/nabs-voxy-height-compat-1.3.0+26.3.jar'),mods[0].parent/'flexible-build-height-1.0.8.jar'])
        from unittest.mock import patch
        try:
            with patch.object(voxy_bake,"dependencies",return_value=(env,mods)): voxy_bake.bake(root,-2032,2032,lambda *a:None)
        finally:
            log=next(Path(tmp).glob('*.log')).read_text(errors='replace')
            print([line for line in log.splitlines() if "Verified" in line] or log[-2200:])
        print(list((root/'voxy').iterdir()))
if __name__=='__main__': test_cache()
