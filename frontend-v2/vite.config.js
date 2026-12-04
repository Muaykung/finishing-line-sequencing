import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

function openExcelReadOnlyPlugin() {
  const excelCandidates = [
    'C:\\Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE',
    'C:\\Program Files (x86)\\Microsoft Office\\root\\Office16\\EXCEL.EXE',
  ];
  return {
    name: 'open-excel-readonly',
    configureServer(server) {
      server.middlewares.use('/local-open-excel', (req, res) => {
        if (req.method !== 'POST') {
          res.statusCode = 405;
          res.end(JSON.stringify({ error: 'Method not allowed' }));
          return;
        }
        try {
          const url = new URL(req.url, 'http://127.0.0.1:4190');
          const source = url.searchParams.get('source');
          if (source !== 'station1' && source !== 'paint') {
            res.statusCode = 400;
            res.end(JSON.stringify({ error: 'Invalid source' }));
            return;
          }
          const cfgPath = path.resolve(__dirname, '../output/excel-sources.json');
          const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf-8').replace(/^\uFEFF/, ''));
          const filePath = cfg[source];
          if (!filePath || !fs.existsSync(filePath)) {
            res.statusCode = 404;
            res.end(JSON.stringify({ error: 'Excel file not found' }));
            return;
          }
          const excelExe = excelCandidates.find((p) => fs.existsSync(p));
          if (!excelExe) {
            res.statusCode = 500;
            res.end(JSON.stringify({ error: 'Microsoft Excel not found on this PC' }));
            return;
          }
          const child = spawn(excelExe, ['/r', filePath], {
            detached: true,
            stdio: 'ignore',
          });
          child.unref();
          res.setHeader('Content-Type', 'application/json');
          res.end(JSON.stringify({ ok: true, filename: path.basename(filePath) }));
        } catch (err) {
          res.statusCode = 500;
          res.setHeader('Content-Type', 'application/json');
          res.end(JSON.stringify({ error: err.message }));
        }
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), openExcelReadOnlyPlugin()],
  server: {
    host: '127.0.0.1',
    port: 4190,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:4182',
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq) => {
            proxyReq.removeHeader('origin');
          });
        },
      },
    },
  },
});
