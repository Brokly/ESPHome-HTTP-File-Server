// Offline fallback for this source only. Rename selected lexical identifiers using AST,
// never property names or string contents. TypeScript must be available.
const ts=require('typescript'),fs=require('fs');
const src=fs.readFileSync(0,'utf8');const f=ts.createSourceFile('httpfs.js',src,ts.ScriptTarget.Latest,true,ts.ScriptKind.JS);
const map={usagePercent:'P',total:'T',used:'U',busy:'B',timer:'M',interval:'I',loading:'L',size:'Z',status:'S',schedule:'Q',refresh:'R',removeFile:'D',upload:'W',rows:'Y',name:'N',file:'F',chunk:'C',start:'A',end:'E',drop:'G'};
const edits=[];function visit(n){if(ts.isIdentifier(n)&&map[n.text]){const p=n.parent;if(!(ts.isPropertyAccessExpression(p)&&p.name===n)&&!(ts.isPropertyAssignment(p)&&p.name===n))edits.push([n.getStart(f),n.end,map[n.text]]);}ts.forEachChild(n,visit);}visit(f);let out=src;for(const [a,b,v] of edits.reverse())out=out.slice(0,a)+v+out.slice(b);process.stdout.write(out.split('\n').map(s=>s.trim()).filter(Boolean).join(''));
