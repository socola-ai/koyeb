const fs = require('fs');  
let content = fs.readFileSync('vite.config.mjs', 'utf8');  
content = content.replace(/resolve\(__dirname/g, 'resolve(process.cwd()');  
fs.writeFileSync('vite.config.mjs', content);  
console.log('Patched');  
