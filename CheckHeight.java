import io.github.flexibleheight.HeightSettings;
import java.nio.file.Path;
class CheckHeight {
    public static void main(String[] args) throws Exception {
        net.minecraft.SharedConstants.tryDetectVersion();
        net.minecraft.server.Bootstrap.bootStrap();
        var settings = HeightSettings.read(Path.of(args[0]));
        if (settings.minY()!=Integer.parseInt(args[1]) || settings.maxY()!=Integer.parseInt(args[2])
            || settings.allowed().min()!=settings.minY() || settings.allowed().max()!=settings.maxY())
            throw new AssertionError(settings);
        System.out.println(settings);
    }
}

