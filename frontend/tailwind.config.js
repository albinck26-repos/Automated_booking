/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        nhsp: {
          50: '#eef7ff',
          100: '#d8ecff',
          500: '#0072ce',
          600: '#0069bb',
          700: '#005296',
          900: '#003057',
        }
      }
    },
  },
  plugins: [],
}
