const test=require('node:test'),assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm'),path=require('path');
// Use the actual render functions without starting a browser or executing setup.
const source=fs.readFileSync(path.join(__dirname,'../app.js'),'utf8');
function extract(name){const start=source.indexOf('function '+name+'(');assert(start>=0);const end=source.indexOf('\n}\n',start)+2;return source.slice(start,end);}
test('release refresh preserves the graphical installer instead of an AppImage or shell command',()=>{
 const ids=['header-download-btn','hero-all-releases-btn','primary-download-btn','hero-asset-meta','latest-tag-display','latest-date-display','latest-assets','latest-changelog','review-env','releases-table-body','toggle-all-releases-btn','releases-sync-status'];
 const elements=Object.fromEntries(ids.map(id=>[id,{textContent:'',innerHTML:'',value:'',removeAttribute(name){delete this[name];}}]));
 elements['primary-download-btn'].download='old.AppImage';
 const c={document:{getElementById:id=>elements[id]},allReleasesCache:[],showAllReleases:false,getInstallableAssets:rel=>rel.assets,formatDate:s=>s,escapeHtml:s=>String(s),parseChangelog:()=>['fix']};
 vm.createContext(c);vm.runInContext(extract('renderReleaseTableRows')+'\n'+extract('renderReleases'),c);
 c.renderReleases([{tag_name:'v1.3.3',published_at:'today',body:'fix',html_url:'https://github.com/release',assets:[{name:'HyperDrain-1.3.3.AppImage',browser_download_url:'https://github.com/payload.AppImage',size:1234}]}],'live');
 assert.equal(elements['primary-download-btn'].href,'./HyperDrain-Setup-amd64.deb');assert.equal(elements['primary-download-btn'].textContent,'Install HyperDrain');assert.equal(elements['primary-download-btn'].download,'HyperDrain-Setup-amd64.deb');
 assert.equal(elements['header-download-btn'].href,'./HyperDrain-Setup-amd64.deb');assert.equal(elements['header-download-btn'].download,'HyperDrain-Setup-amd64.deb');
 assert(elements['latest-assets'].innerHTML.includes('HyperDrain-Setup-amd64.deb.sha256'));assert(!elements['latest-assets'].innerHTML.includes('payload.AppImage'));
 assert(elements['releases-table-body'].innerHTML.includes('href="#install"'));assert(!elements['releases-table-body'].innerHTML.includes('payload.AppImage'));
});

test('static install buttons work before release metadata loads and require no terminal',()=>{
 const html=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
 for(const id of ['header-download-btn','primary-download-btn','native-install-btn']){
  assert.match(html,new RegExp('id="'+id+'"\\s+href="\\./HyperDrain-Setup-amd64\\.deb" download="HyperDrain-Setup-amd64\\.deb"'));
 }
 assert(!html.includes('install-cmd'));assert(!html.includes('HyperDrain-Setup.sh'));assert(!html.includes('bash ~/'));
 assert(html.includes('Software Install'));assert(html.includes('applications menu'));
});
