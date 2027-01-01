package com.cleanyourtablet.home;

import java.util.ArrayList;
import java.util.List;

/** Pin list edits that do not need a device. */
final class PinLayout {
    private PinLayout() {}

    /** Drop one package from a pin or dock list. Other entries keep their order. */
    static List<String> withoutPackage(List<String> packages, String removed) {
        List<String> kept = new ArrayList<>();
        if (packages == null) {
            return kept;
        }
        for (String packageName : packages) {
            if (packageName != null && !packageName.equals(removed)) {
                kept.add(packageName);
            }
        }
        return kept;
    }

    /** A replace (update) is not an uninstall, so pins stay. */
    static boolean shouldPruneUserPins(boolean replacing) {
        return !replacing;
    }
}
