import { cameraName, isBackCamera } from "./camera";

test("back cameras are recognised by their label", () => {
  expect(isBackCamera("Back Camera")).toBe(true);
  expect(isBackCamera("camera2 0, facing back")).toBe(true);
  expect(isBackCamera("Rear camera")).toBe(true);
  expect(isBackCamera("FaceTime HD Camera")).toBe(false);
  expect(isBackCamera("camera2 1, facing front")).toBe(false);
  expect(isBackCamera("Integrated Webcam")).toBe(false);
  expect(cameraName({ id: "1", label: "camera2 1, facing front" })).toMatch(/^Front camera/);
  expect(cameraName({ id: "2", label: "Integrated Webcam" })).toBe("Integrated Webcam");
});
