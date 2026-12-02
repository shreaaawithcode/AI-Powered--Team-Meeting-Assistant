/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F5F6F8",
        ink: "#172033",
        muted: "#58647A",
        faint: "#8892A6",
        line: "#E2E6ED",
        accent: { DEFAULT: "#0F766E", dark: "#0B5F58", soft: "#E4F2F0" },
        ok: { DEFAULT: "#15803D", soft: "#E5F4EA" },
        warn: { DEFAULT: "#B45309", soft: "#FBF0DC" },
        bad: { DEFAULT: "#B42318", soft: "#FBE8E6" },
        // one colour per AI persona, used consistently across the whole app
        pm: "#B7791F",
        backend: "#2F5FD0",
        frontend: "#7C4DCC",
        mobile: "#C0396B",
      },
      fontFamily: { sans: ['"Figtree Variable"', "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
