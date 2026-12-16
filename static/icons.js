// Original, consistent 24-unit strokes. Navigation always includes a text label.
const lines = {
  selected:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  incorrect:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9 9l6 6m-6 0 6-6",
  exit:"M10 3H4v18h6M9 12h12m-5-5 5 5-5 5",
  bell:"M6 9a6 6 0 1 1 12 0c0 6 2 6 2 8H4c0-2 2-2 2-8m4 11a2.5 2.5 0 0 0 4 0",
  brand: "M2 12h4l3-8 5 16 3-8h5",
  course: "M3 5q5-2 9 1 4-3 9-1v15q-5-2-9 0-4-2-9 0ZM12 6v14",
  chat: "M20 14a5 5 0 0 1-5 5H9l-5 3 1-5a6 6 0 0 1-2-5V9a6 6 0 0 1 6-6h5m4-2v8m-4-4h8M8 10h4m-4 4h7",
  doubts: "M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1ZM9 8h6m-6 4h4",
  memory: "M6 3h13v18H6a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3Zm-3 15a3 3 0 0 1 3-3h13M9 3v7l2.5-2L14 10V3",
  close: "M6 6l12 12M18 6 6 18",
  review: "M3 5v5h5M3.5 10a9 9 0 1 1 1.2 7M12 7v5l3 2",
  person: "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2",
  profile: "M3 20h18M5 16v-5m7 5V4m7 12V8",
  next: "m9 5 7 7-7 7", down:"m5 9 7 7 7-7", back:"m14 5-7 7 7 7",
  arrow: "M4 12h16m-6-6 6 6-6 6", plus:"M12 5v14M5 12h14",
  check: "m5 12 4 4L19 6", circle:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM8 12l3 3 5-6",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 11v5m0-9v.2",
  transistor: "M2 12h7m0-7v14m0-10 9-5V2M9 15l9 5v2m-4-2 4 .2-1-4",
  ports: "M2 8h12m-4-4 4 4-4 4m12 4H10m4-4-4 4 4 4",
  bias: "M4 2v18h18M5 5l15 14M12 12a2.5 2.5 0 1 1 .1.1",
  model: "M2 12h4l6-8 6 8-6 8-6-8m12 0h4m-10 3V9m-2 2 2-2 2 2",
  gain: "M2 12h4V4l14 8-14 8v-8m14 0h2",
  clip: "M2 12c2 0 2-7 4-7h4c3 0 3 14 6 14h3c2 0 2-7 3-7",
  compare: "M2 7h4l5-4v8L6 7m5 0h10M2 17h10m0-4v8l6-4h4",
  lab: "M8 3h8m-6 0v6l-6 10q-1 2 2 2h12q3 0 2-2L14 9V3M8 14h8",
  hint: "M9 17h6m-5 4h4M9 17c0-3-4-4-4-8a7 7 0 0 1 14 0c0 4-4 5-4 8",
  menu: "M4 6h16M4 12h11M4 18h16",
  send: "M12 20V4m-7 7 7-7 7 7"
};
function icon(name, size = 20) {
  return `<svg width="${size}" height="${size}" class="icon" aria-hidden="true" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <path d="${lines[name]}"/></svg>`;
}
document.querySelectorAll("[data-icon]").forEach(el => el.innerHTML = icon(el.dataset.icon));
