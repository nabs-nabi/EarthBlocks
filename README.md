# EarthBlocks

Turn real-world elevation data into Minecraft Java Edition worlds. EarthBlocks supports 26.3 Fabric and 1.21.11. It exports Minecraft saves directly and can also produce GeoTIFFs, a heightmap, and a WorldPainter project for editing.

## Run on Windows

Install Python 3.12 and Node.js. From the repository root, run:

```powershell
python -m pip install -r requirements.txt
npm ci
python -X utf8 app.py
```

You can also launch the app with `Start.cmd` after installing the dependencies. If the browser does not open automatically, visit <http://127.0.0.1:18764>. Keep the terminal open while exporting.

For the optional WorldPainter export, install Java and WorldPainter for Windows. Put the WorldPainter installation under `WP/WorldPainter` so that `wpscript.exe` and `worldpainter.exe` are available there.

## Generate a world

1. Choose a center on the map, search for a place, or enter latitude and longitude. The rectangle on the map is approximate.
2. Set width and length in multiples of 32 m. Try 512 × 512 m first. EarthBlocks asks for confirmation above 64 km². Large exports can take hours.
3. Pick a Minecraft version, a scale, and the terrain options. Open **Preview terrain in 3D** to inspect the center of the selection, then click **Generate world**.
4. Copy the generated folder containing `level.dat` into your Minecraft instance's `saves` folder. Copy each `_P001`, `_P002`, etc. folder separately for a split export. The worlds use Creative mode, with void outside the selected area.

For 26.3, install Fabric API and Flexible Build Height 1.0.8 before opening the world. The exported `flexible-build-height.txt` stores the inclusive physical and placement ranges. Use `/buildheight` in game to check the active limits. For 1.21.11, install that version in the default Minecraft launcher directory before exporting and keep the generated height datapack in the world.

## Scale and elevation

- **One world** applies the same scale to X, Y, and Z. Choose 1:N, where N is the number of real-world meters per block. If the requested scale produces more than 4,046 blocks of vertical relief, EarthBlocks scales all three axes down further. With 1:2 and up to 8,092 m of elevation difference, an 8,000 × 8,000 m selection exports as 4,000 × 4,000 blocks.
- **Keep 1:1** divides areas that exceed the elevation range into separate worlds. If a 32 × 32 m area still exceeds the range, use one-world scaling. For water deeper than the world height, disable water filling or use one-world scaling.
- Width and length have no fixed app cap. Disk space, terrain coverage, and coordinate limits still apply. Estimates exclude downloaded tiles and Voxy caches. The completion message reports actual output size.
- North is −Z and east is +X. In a 1:1 export, add the recorded `offset` to a point's elevation to obtain its world Y. For scaled output, use `round((elevation - minimum) * scale) + minimum + offset`. Each world's center is X=0, Z=0.

## Terrain, land cover, and snow

- **Terrain refinement** defaults to 55%. Setting it to 0% rounds the original interpolated elevation. At 100%, the algorithm changes elevations by up to ±6 m before rounding. It models slope, drainage, deposition, and erosion.
- **Natural mix** selects surface blocks from elevation, latitude, slope, and drainage. **Custom layers** allows one surface block, three subsoil blocks, and a deep material. **Single block** uses one material for those layers. Water and the bottom bedrock layer are handled separately.
- **10 rock shades** runs from blackstone, mud, smooth basalt, basalt, cobbled deepslate, deepslate, tuff, dead brain coral block, and stone to andesite. Northwest-facing slopes tend to be lighter. Set both shade limits to the same value to use one rock type. Land-cover classifications can override rock selection in natural mode.
- **Use real-world land cover** applies ESA WorldCover classes at approximately 10 m resolution. **Generate trees and grass** independently controls oak trees and short grass. Water filling can also flood inland areas below the selected sea level.
- **Add snow layers on snow blocks** is on by default. It adds one to six layers based on local slope and terrain shape. Clear the box when exporting or re-exporting to produce snow blocks without the extra surface layers.

## Previews and editing

The 3D preview covers the central 320 m before export or up to 320 blocks after export. It shows simplified surface colors, water, and vegetation. Use **Original** and **Refined** to compare elevations. **Saved worlds** opens the exported overview and central preview, or re-exports the source project for 26.3 using the current scale and snow-layer setting. Start a new project to recalculate surface materials.

`Projects/<project>` contains `Source.tif`, `DEM.tif`, `Blocks.tif`, `Plants.tif`, `Overview.png`, and `info.json`. The block IDs in `Blocks.tif` follow the `names` list in `world.py`. In `Plants.tif`, 1 denotes short grass and 4–6 records trunk height. Scaled exports store resampled rasters in `Output`. The metadata records the requested and final scale, output block dimensions, and offsets for each world.

For outputs up to 67,108,864 pixels, `Heightmap.png` encodes elevation in meters plus 32,768. With WorldPainter installed, EarthBlocks also creates `terrain.world` and writes diagnostics to `Painter.log`. The WorldPainter project is for heightmap editing, while the Minecraft export contains the generated block placement. A split export's editing project may use a different vertical scale from its individual worlds.

## Optional Voxy LOD pregeneration

**Prebuild Voxy LODs** is off by default and available for 26.3. It saves LOD levels 0–4 in the world, with separate caches for split worlds. Copy the entire world including the `voxy` folder. The baker approximates vertical skylight, and its output requires extra time and storage.

The Windows baker uses the Modrinth App installation of Minecraft 26.3 with Fabric Loader 0.20.1, Java 25, Voxy 0.2.21-beta, Sodium, and Fabric API. By default it looks in the `Build` profile for mods. Set `EARTHBLOCKS_MODS` to a different mods directory if needed. Prepare `earthblocks-bake.jar` with `python -X utf8 compile_bake.py` using JDK 25 and the Nabs Voxy Height Compat 1.3.0 JAR in that profile. Use that compatibility mod when playing expanded-height Voxy worlds. If baking fails, see the project's `*-voxy.log`.

## Data sources

- [Mapzen Terrain Tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) provide elevation. EarthBlocks resamples to a 1 m grid. Source resolution varies by area.
- [ESA WorldCover 2021 v200](https://esa-worldcover.org/en/data-access) is licensed under CC BY 4.0. Contains modified Copernicus Sentinel data (2021) processed by the ESA WorldCover consortium.
- Map and place search © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Queries go to Nominatim and results are cached locally. Set `EARTHBLOCKS_SEARCH_URL` to use a compatible search provider.
