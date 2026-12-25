// Bundles the React app into static/
const fs = require('fs')
const esbuild = require('esbuild')

fs.mkdirSync('static', { recursive: true })
fs.copyFileSync('frontend/index.html', 'static/index.html')
esbuild.build({
  entryPoints: { app: 'frontend/src/main.jsx' },
  bundle: true,
  nodePaths: (process.env.NODE_PATH || '').split(require('path').delimiter).filter(Boolean),
  minify: true,
  jsx: 'automatic',
  define: { 'process.env.NODE_ENV': '"production"' },
  outdir: 'static',
}).then(() => console.log('Frontend built into static/')).catch(() => process.exit(1))
