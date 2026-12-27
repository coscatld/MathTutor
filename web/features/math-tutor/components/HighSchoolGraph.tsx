"use client";

import { useMemo } from "react";
import { schoolGraph, type SchoolGraphProps } from "../lib/high-school-graph";
import SchoolCalculus from "./SchoolCalculus";
import SchoolSolid from "./SchoolSolid";

/** A changed problem resets the view. Switching between hints, inspection and
 * solutions preserves the exploration, while filtering all assisted overlays. */
export default function HighSchoolGraph(props: SchoolGraphProps) {
  const graph = useMemo(() => schoolGraph(props.problem), [props.problem]);
  if (!graph) return null;
  return graph.kind === "function" ?
    <SchoolCalculus key={props.problem} {...props} formula={graph} /> :
    <SchoolSolid key={props.problem} {...props} info={graph} />;
}
