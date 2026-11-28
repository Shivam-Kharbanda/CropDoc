const KEY='cropdoc-demo'
export function readStore(){ try{return JSON.parse(localStorage.getItem(KEY)||'{}')}catch{return {}} }
export function writeStore(data){ localStorage.setItem(KEY,JSON.stringify(data)) }
export function getUser(){ return readStore().user || null }
export function setUser(user){ const s=readStore(); s.user=user; writeStore(s) }
export function getScans(){ return readStore().scans || [] }
export function saveScan(scan){ const s=readStore(); s.scans=[scan,...(s.scans||[])]; writeStore(s) }
export function deleteScan(id){ const s=readStore(); s.scans=(s.scans||[]).filter(x=>x.id!==id); writeStore(s) }
export function getCrops(){ return readStore().crops || ['Tomato','Wheat','Potato'] }
export function setCrops(crops){ const s=readStore(); s.crops=crops; writeStore(s) }
export function demoPredict(crop){
  const options = crop==='Tomato' ? ['Early Blight','Healthy'] : crop==='Potato' ? ['Late Blight','Healthy'] : ['Healthy','Early Blight']
  const disease=options[Math.floor(Math.random()*options.length)]
  return { disease, confidence: disease==='Healthy'?94+Math.floor(Math.random()*5):84+Math.floor(Math.random()*12), severity:disease==='Healthy'?'Low':disease==='Late Blight'?'High':'Moderate', demo:true }
}
