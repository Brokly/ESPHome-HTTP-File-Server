const fs=require('fs');
const terser=require('terser');
const CleanCSS=require('clean-css');
const {minify}=require('html-minifier-terser');
(async()=>{const html=fs.readFileSync(0,'utf8');const result=await minify(html,{collapseWhitespace:true,removeComments:true,removeRedundantAttributes:true,removeAttributeQuotes:true,minifyCSS:css=>new CleanCSS().minify(css).styles,minifyJS: false});const match=result.match(/<script>([\s\S]*?)<\/script>/);if(!match)throw Error('Missing script');const js=await terser.minify(match[1],{toplevel:true,compress:{passes:2},mangle:true});process.stdout.write(result.replace(match[0],()=>'<script>'+js.code+'</script>'));})().catch(e=>{console.error(e);process.exit(1)});
