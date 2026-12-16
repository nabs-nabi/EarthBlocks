var hm=wp.getHeightMap().fromFile(argv[1]).go();
var span=+argv[5] || (+argv[3]-argv[2]);
var base=span>2031?2031-span:0;
var world=wp.createWorld().fromHeightMap(hm).fromLevels(+argv[2],+argv[3]).toLevels(base,base+span).withLowerBuildLimit(base< -64?-2032:-64).withUpperBuildLimit(span<320?320:2032).withWaterLevel(base< -64?-2032:-64).go();
wp.saveWorld(world).toFile(argv[4]).go();
