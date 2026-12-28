// Dark, light, or the same as Windows. The browser remembers the choice, and style.css has the colours for both.
export const currentLook = () => localStorage.getItem("look") || "dark";

export function chooseLook(name) {
  localStorage.setItem("look", name);
  document.documentElement.style.colorScheme = name === "pc" ? "light dark" : name;
}
