package com.cleanyourtablet.home;

/** Column counts for phone vs tablet and portrait vs landscape. Tiles stay at least 96dp. */
final class GridMetrics {
    static final int MIN_TILE_DP = 96;

    private GridMetrics() {}

    static int columns(int widthDp, boolean landscape) {
        if (widthDp < 600) {
            return landscape ? 4 : 3;
        }
        if (widthDp < 840) {
            return landscape ? 5 : 4;
        }
        return landscape ? 6 : 4;
    }

    static int tileSizeDp(int widthDp, int columns, int horizontalPaddingDp) {
        int usable = Math.max(MIN_TILE_DP, widthDp - horizontalPaddingDp);
        int gap = 12;
        int size = (usable - gap * (columns - 1)) / Math.max(1, columns);
        return Math.max(MIN_TILE_DP, size);
    }
}
