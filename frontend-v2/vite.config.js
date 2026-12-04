import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

function readConfiguredExcelFiles() {
  const outDir = path.resolve(__dirname, '../output');
  const sourcesPath = path.join(outDir, 'excel-sources.json');
  const finishingPath = path.join(outDir, 'finishing-source.json');
  const entries = [];

  const labels = {
    station1: 'Station 1 · Moulding',
    grind: 'Grinding',
    paint: 'Station 2 · Paint',
    packing: 'Packing Online',
    routing: 'WIP Finishing (Routing OE/IAM)',
  };

  if (fs.existsSync(sourcesPath)) {
    const cfg = JSON.parse(fs.readFileSync(sourcesPath, 'utf-8').replace(/^\uFEFF/, ''));
    for (const key of ['station1', 'grind', 'paint', 'packing']) {
      if (typeof cfg[key] === 'string' && cfg[key].trim()) {
        const filePath = cfg[key];
        const exists = fs.existsSync(filePath);
        const stat = exists ? fs.statSync(filePath) : null;
        entries.push({
          key,
          label: labels[key] || key,
          filename: path.basename(filePath),
          path: filePath,
          available: exists,
          sizeBytes: stat ? stat.size : 0,
        });
      }
    }
  }

  if (fs.existsSync(finishingPath)) {
    const fcfg = JSON.parse(fs.readFileSync(finishingPath, 'utf-8').replace(/^\uFEFF/, ''));
    if (typeof fcfg.routingWorkbook === 'string' && fcfg.routingWorkbook.trim()) {
      const filePath = fcfg.routingWorkbook;
      const exists = fs.existsSync(filePath);
      const stat = exists ? fs.statSync(filePath) : null;
      entries.push({
        key: 'routing',
        label: labels.routing,
        filename: path.basename(filePath),
        path: filePath,
        available: exists,
        sizeBytes: stat ? stat.size : 0,
      });
    }
  }

  return entries;
}

function localExcelFilesPlugin() {
  return {
    name: 'local-excel-files',
    configureServer(server) {
      server.middlewares.use('/local-excel-files', (req, res) => {
        try {
          const files = readConfiguredExcelFiles();
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({ files }));
        } catch (err) {
          res.statusCode = 500;
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({ error: err.message }));
        }
      });

      server.middlewares.use('/local-download-excel', (req, res) => {
        try {
          const url = new URL(req.url, 'http://127.0.0.1:4190');
          const key = url.searchParams.get('key');
          const files = readConfiguredExcelFiles();
          const match = files.find((f) => f.key === key);
          if (!match || !match.available) {
            res.statusCode = 404;
            res.setHeader('Content-Type', 'application/json; charset=utf-8');
            res.end(JSON.stringify({ error: 'Excel file not available' }));
            return;
          }
          const data = fs.readFileSync(match.path);
          res.setHeader(
            'Content-Type',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
          );
          res.setHeader(
            'Content-Disposition',
            `attachment; filename="${encodeURIComponent(match.filename)}"`
          );
          res.setHeader('Content-Length', String(data.length));
          res.end(data);
        } catch (err) {
          res.statusCode = 500;
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({ error: err.message }));
        }
      });

      server.middlewares.use('/local-open-excel-desktop', (req, res) => {
        if (req.method !== 'POST') {
          res.statusCode = 405;
          res.end(JSON.stringify({ error: 'Method not allowed' }));
          return;
        }
        try {
          const url = new URL(req.url, 'http://127.0.0.1:4190');
          const key = url.searchParams.get('key');
          const files = readConfiguredExcelFiles();
          const match = files.find((f) => f.key === key);
          if (!match || !match.available) {
            res.statusCode = 404;
            res.setHeader('Content-Type', 'application/json; charset=utf-8');
            res.end(JSON.stringify({ error: 'Excel file not available' }));
            return;
          }
          // Delegate to interactive Windows Explorer shell so Excel opens visibly on desktop
          const child = spawn('explorer.exe', [match.path], {
            detached: true,
            stdio: 'ignore',
          });
          child.unref();
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({ ok: true, filename: match.filename }));
        } catch (err) {
          res.statusCode = 500;
          res.setHeader('Content-Type', 'application/json; charset=utf-8');
          res.end(JSON.stringify({ error: err.message }));
        }
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), localExcelFilesPlugin()],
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
