/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Agricultural green as the primary brand colour.
        leaf: {
          50: '#f0fdf4',
          100: '#dcfce7',
          200: '#bbf7d0',
          300: '#86efac',
          400: '#4ade80',
          500: '#22c55e',
          600: '#16a34a',
          700: '#15803d',
          800: '#166534',
          900: '#14532d',
          950: '#052e16',
        },
        soil: {
          50: '#faf8f5',
          100: '#f0e9df',
          200: '#e0d2c0',
          300: '#c9b199',
          400: '#b08e70',
          500: '#9c7454',
          600: '#875e47',
          700: '#6f4b3c',
          800: '#5d4035',
          900: '#4f372f',
        },
        // Severity palette, shared with the backend's colour hints.
        severity: {
          healthy: '#16a34a',
          mild: '#eab308',
          moderate: '#f97316',
          severe: '#dc2626',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        // Headlines, metrics and nav use a distinct display face for a more
        // clinical/precision feel, matching the CropDoc design system.
        display: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
      },
      borderRadius: {
        '2xl': '1rem',
        '3xl': '1.5rem',
      },
      boxShadow: {
        // Tonal elevation levels (no heavy drop shadows - stays crisp on
        // matte/anti-glare phone screens used outdoors).
        elevated: '0 4px 16px -2px rgba(15, 23, 42, 0.08)',
        modal: '0 12px 32px -4px rgba(15, 23, 42, 0.16)',
        glow: '0 8px 24px -6px rgba(21, 128, 61, 0.45)',
        'glow-lg': '0 16px 40px -8px rgba(21, 128, 61, 0.4)',
      },
      keyframes: {
        'fade-in': {
          '0%': { opacity: '0', transform: 'translateY(6px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'scale-in': {
          '0%': { opacity: '0', transform: 'scale(0.97)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        'slide-up': {
          '0%': { transform: 'translateY(100%)' },
          '100%': { transform: 'translateY(0)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0) rotate(var(--float-rotate, 0deg))' },
          '50%': { transform: 'translateY(-10px) rotate(var(--float-rotate, 0deg))' },
        },
        'spin-slow': {
          '0%': { transform: 'rotate(0deg)' },
          '100%': { transform: 'rotate(360deg)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 0.3s ease-out',
        'scale-in': 'scale-in 0.2s ease-out',
        'slide-up': 'slide-up 0.25s ease-out',
        float: 'float 6s ease-in-out infinite',
        'float-delayed': 'float 7s ease-in-out 1.2s infinite',
        'spin-slow': 'spin-slow 16s linear infinite',
      },
    },
  },
  plugins: [],
}
