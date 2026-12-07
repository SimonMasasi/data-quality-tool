import { atom } from "jotai";

/** Columns the user picked in the explorer; the analysis wizard (Phase 2) starts from this. */
export type AnalysisSelection = {
  connectionId: string;
  schema: string;
  table: string;
  columns: string[];
};

export const analysisSelectionAtom = atom<AnalysisSelection | null>(null);
