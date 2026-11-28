/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: { extend: {
    colors: { forest: '#173d2a', leaf: '#3d8b57', cream: '#f7f5ee', sage: '#e7eee5' },
    fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui'] },
    boxShadow: { soft: '0 12px 35px rgba(20, 50, 35, .07)' }
  }},
  plugins: []
}