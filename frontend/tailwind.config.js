/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        petrol: {
          DEFAULT: '#073B46',
          dark: '#052A32',
        },
        ink: '#102A32',
        mist: '#F3F7F7',
        ocean: {
          DEFAULT: '#08776F',
          dark: '#065A54',
        },
        mint: '#55EBC5',
        lavender: '#A78BFA',
        risk: {
          low: '#22C55E',
          moderate: '#F59E0B',
          high: '#F97316',
          severe: '#EF4444',
          'no-travel': '#7F1D1D',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Geist', 'system-ui', 'sans-serif'],
      },
      spacing: {
        '18': '4.5rem',
        '88': '22rem',
        '90': '22.5rem',
      },
      borderRadius: {
        '4xl': '2rem',
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
    },
  },
  plugins: [],
}
