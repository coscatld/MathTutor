// Lazy boundary for the camera only. Keep Three.js and its loader out of
// the workbench chunk so missing optional assets cannot break chat or SVG.
export { OrthographicCamera, Vector3 } from "three";
