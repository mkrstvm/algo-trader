/**
 * Series colours, validated with the dataviz palette checker on the ink surface (#0f1a24):
 * lightness band, chroma, colour-blind separation and 3:1 contrast all pass. The brand
 * marigold is too light for a data mark, so the lead series uses the palette's dark amber.
 */
export const SERIES_COLOURS = ["#d28e05", "#338ced", "#00a888"] as const;

export type Series<K extends string> = { key: K; label: string; colour: string };
