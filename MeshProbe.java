package earthblocks;

import java.util.Arrays;
import me.cortex.voxy.common.world.WorldSection;
import me.cortex.voxy.common.world.other.Mapper;
import io.github.nabs.voxyheight.Buried;

public class MeshProbe {
    static WorldSection full(int x,int y,int z) {
        var s=WorldSection._createRawUntrackedUnsafeSection(0,x,y,z);
        Arrays.fill(s._unsafeGetRawDataArray(),Mapper.composeMappingId((byte)0,1,0));
        return s;
    }
    public static void test() {
        var center=full(0,0,0);
        class Faces implements Buried.Neighbors {
            int hole=-1;
            public WorldSection get(int x,int y,int z) {
                var neighbor=full(x,y,z);
                int direction=x!=0?1+x:y!=0?4+y:7+z;
                if (direction==hole) neighbor.set(x==0?5:x>0?0:31,y==0?8:y>0?0:31,z==0?16:z>0?0:31,0L);
                return neighbor;
            }
            public void release(WorldSection s) {}
        }
        var faces=new Faces();
        if(!Buried.enclosed(center,1,faces)) throw new AssertionError("buried");
        for(int h:new int[]{0,2,3,5,6,8}) {
            faces.hole=h;
            if(Buried.enclosed(center,1,faces)) throw new AssertionError("open face "+h);
        }
        faces.hole=-1;
        center.set(12,12,12,0L);
        if(Buried.enclosed(center,1,faces)) throw new AssertionError("cave");
        System.out.println("Verified buried, all six openings and cave");
    }
}
