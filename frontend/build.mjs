import {build} from 'esbuild'
import {copyFileSync} from 'node:fs'
await build({entryPoints:['src/console.ts'],bundle:true,minify:true,outdir:'dist',alias:{vue:'vue/dist/vue.esm-bundler.js'},define:{'process.env.NODE_ENV':'"production"','__VUE_OPTIONS_API__':'true','__VUE_PROD_DEVTOOLS__':'false','__VUE_PROD_HYDRATION_MISMATCH_DETAILS__':'false'}})
copyFileSync('src/index.html','dist/index.html')
