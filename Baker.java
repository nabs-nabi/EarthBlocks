package earthblocks;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.InflaterInputStream;
import net.minecraft.nbt.*;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.biome.*;
import net.minecraft.world.level.dimension.BuiltinDimensionTypes;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.core.Holder;
import me.cortex.voxy.commonImpl.WorldIdentifier;
import me.cortex.voxy.common.world.*;
import me.cortex.voxy.common.world.other.Mapper;
import me.cortex.voxy.common.voxelization.*;
import me.cortex.voxy.common.config.section.SectionSerializationStorage;
import me.cortex.voxy.common.config.storage.rocksdb.RocksDBStorageBackend;
import me.cortex.voxy.common.config.storage.other.CompressionStorageAdaptor;
import me.cortex.voxy.common.config.compressors.ZSTDCompressor;

public final class Baker implements net.fabricmc.loader.api.entrypoint.PreLaunchEntrypoint {
    public void onPreLaunch() {
        try {
            net.minecraft.SharedConstants.tryDetectVersion();
            net.minecraft.server.Bootstrap.bootStrap();
            if(net.fabricmc.loader.api.FabricLoader.getInstance().isModLoaded("nabs_voxy_height_compat")) probe();
            run();
            System.exit(0);
        } catch(Throwable t) { t.printStackTrace(); System.exit(2); }
    }
    private void probe() throws Exception {
        Class.forName("me.cortex.voxy.common.world.service.VoxelIngestService",false,getClass().getClassLoader());
        Class.forName("me.cortex.voxy.client.core.rendering.building.RenderDataFactory",false,getClass().getClassLoader());
        var s=WorldSection._createRawUntrackedUnsafeSection(0,0,0,0);
        Arrays.fill(s._unsafeGetRawDataArray(),123L);
        var retire=WorldSection.class.getDeclaredMethod("trySetFreed");
        var resume=WorldSection.class.getDeclaredMethod("primeForReuse");
        retire.setAccessible(true);
        resume.setAccessible(true);
        if (!(boolean)retire.invoke(s) || s._unsafeGetRawDataArray()!=null) throw new AssertionError("compression");
        resume.invoke(s);
        if(s._unsafeGetRawDataArray()[32767]!=123L) throw new AssertionError("expansion");
        s._unsafeGetRawDataArray()[88]=89;
        if (!(boolean)retire.invoke(s) || s._unsafeGetRawDataArray()[88]!=89) throw new AssertionError("mixed");
        MeshProbe.test();
        System.out.println("Verified Voxy mixins");
    }
    SectionSerializationStorage db;
    Mapper mapper;
    Holder<Biome> plains;
    VoxelizedSection vox;
    final Map<ListTag,long[]> palettes=new HashMap<>();
    final List<Map<Integer,WorldSection>> levels=new ArrayList<>();
    record Sample(int x,int y,int z,int hash,byte children) {}
    final Sample[] probes=new Sample[5];
    long uniform, mixed, written;
    void open(Path dir) {
        db=new SectionSerializationStorage(new CompressionStorageAdaptor(new ZSTDCompressor(1),
                new RocksDBStorageBackend(dir.toString())));
        mapper=new Mapper(db);
    }
    void close() { mapper.close(); db.flush(); db.close(); }

    void run() throws Exception {
        int low=Integer.getInteger("earth.low"), high=Integer.getInteger("earth.high");
        String id=new WorldIdentifier(Level.OVERWORLD,BiomeManager.obfuscateSeed(0L),BuiltinDimensionTypes.OVERWORLD).getWorldId();
        if(low< -4 || high>=20) id+="-nabs-lod2-"+low+"_"+high;
        System.out.println("EarthBlocks storage "+id);
        Path dir=Files.createDirectories(Path.of("baked",id,"storage")).toAbsolutePath();
        plains=net.minecraft.data.registries.VanillaRegistries.createWorldLookup()
                .lookupOrThrow(net.minecraft.core.registries.Registries.BIOME).getOrThrow(Biomes.PLAINS);
        vox=VoxelizedSection.createEmpty();
        for(int l=0;l<5;l++) levels.add(new TreeMap<>(Comparator.reverseOrder()));
        File[] files=Path.of(System.getProperty("earth.source"),"dimensions/minecraft/overworld/region")
                .toFile().listFiles((p,n)->n.endsWith(".mca"));
        open(dir);
        try {
            int done=0;
            for(File file:files) {
                try(RandomAccessFile in=new RandomAccessFile(file,"r")) { visit(in,0,0,32); }
                Files.writeString(Path.of("progress"),(++done)+" "+files.length);
            }
        } finally { close(); }
        open(dir);
        try {
            if(mapper.getBlockStateCount()<2) throw new IOException("empty mapping");
            for(int l=0;l<5;l++) {
                Sample p=probes[l];
                WorldSection s=WorldSection._createRawUntrackedUnsafeSection(l,p.x,p.y,p.z);
                int status=db.loadSection(s);
                if(Arrays.hashCode(s._unsafeGetRawDataArray())!=p.hash || s.getNonEmptyChildren()!=p.children)
                    throw new IOException("LOD "+l+" reload failed "+status);
            }
        } finally { close(); }
        String result="Verified LOD 0-4 uniform="+uniform+" mixed="+mixed+" saved="+written;
        System.out.println(result);
        Files.writeString(Path.of("verified"),result);
    }

    // A 32x32 chunk region aligns with all five Voxy grids. Flush each
    // completed subtree immediately, keeping only one column per level.
    void visit(RandomAccessFile in,int x,int z,int size) throws Exception {
        if(size==1) {
            in.seek(4*(x+32*z));
            int offset=in.readInt()>>>8;
            if(offset==0) return;
            in.seek(4096L*offset);
            int len=in.readInt();
            if(in.read()!=2 || len<2 || len>255*4096) throw new IOException("invalid chunk");
            byte[] b=new byte[len-1];
            in.readFully(b);
            try(var stream=new DataInputStream(new InflaterInputStream(new ByteArrayInputStream(b)))) {
                chunk(NbtIo.read(stream));
            }
            return;
        }
        int half=size/2;
        for(int i=0;i<4;i++) visit(in,x+(i&1)*half,z+(i>>1)*half,half);
        int l=Integer.numberOfTrailingZeros(half);
        var column=levels.get(l);
        for(WorldSection s:column.values()) {
            if(s.getNonEmptyChildren()==0) continue;
            db.saveSection(s);
            written++;
            if(probes[l]==null) probes[l]=new Sample(s.x,s.y,s.z,Arrays.hashCode(s._unsafeGetRawDataArray()),s.getNonEmptyChildren());
        }
        column.clear();
    }

    long[] palette(ListTag list) {
        long[] ids=new long[list.size()];
        for(int i=0;i<ids.length;i++) {
            BlockState state=BlockState.CODEC.parse(NbtOps.INSTANCE,list.get(i)).getOrThrow();
            ids[i]=mapper.getBaseId((byte)0,state,plains);
        }
        return ids;
    }
    void chunk(CompoundTag tag) {
        int x=tag.getIntOr("xPos",0),z=tag.getIntOr("zPos",0);
        int[] sky=new int[256];
        Arrays.fill(sky,15);
        ListTag list=tag.getListOrEmpty("sections");
        for(int i=list.size()-1;i>=0;i--) {
            CompoundTag section=(CompoundTag)list.get(i);
            int y=section.getByteOr("Y",(byte)0);
            var states=section.getCompoundOrEmpty("block_states");
            long[] ids=palettes.computeIfAbsent(states.getListOrEmpty("palette"),this::palette);
            vox.setPosition(x,y,z);
            int count=0;
            if(ids.length==1 && !Mapper.isAir(ids[0]) && mapper.getBlockStateOpacity(ids[0])>=15) {
                Arrays.fill(vox.section,ids[0]);
                Arrays.fill(sky,0);
                count=4096;
                uniform++;
            } else {
                mixed++;
                long[] data=states.getLongArray("data").orElse(null);
                int bits=ids.length>16?5:4, per=64/bits;
                for(int j=4095;j>=0;j--) {
                    long id=ids[data==null?0:(int)(data[j/per]>>>(bits*(j%per)))&((1<<bits)-1)];
                    if(!Mapper.isAir(id)) {
                        count++;
                        sky[j&255]=Math.max(0,sky[j&255]-mapper.getBlockStateOpacity(id));
                    }
                    vox.section[j]=Mapper.withLight(id,sky[j&255]);
                }
                vox.lvl0NonAirCount=count;
                WorldVoxilizedSectionMipper.mipSection(vox,mapper);
            }
            vox.lvl0NonAirCount=count;
            if((y< -4 || y>=20) && count>0 && count<64) {
                int last=VoxelizedSection.getBaseIndexForLevel(4);
                vox.section[last]=Mapper.airWithLight(Mapper.getLightId(vox.section[last]));
            }
            for(int l=0;l<5;l++) {
                int shift=l+1, level=l;
                WorldSection s=levels.get(l).computeIfAbsent(y>>shift,
                    sy->{
                        WorldSection raw=WorldSection._createRawUntrackedUnsafeSection(level,x>>shift,sy,z>>shift);
                        // EarthBlocks omits empty sections above the surface.
                        Arrays.fill(raw._unsafeGetRawDataArray(),Mapper.airWithLight(15));
                        return raw;
                    });
                WorldUpdater.insertSectionLvlIntoWorld(vox,s);
                if(count==0) continue;
                if(l==0) { s.addNonEmptyBlockCount(count); s.updateLvl0State(); }
                else s._unsafeSetNonEmptyChildren((byte)(s.getNonEmptyChildren()|
                        (1<<WorldSection.getChildIndex(x>>l,y>>l,z>>l))));
            }
        }
    }
}
