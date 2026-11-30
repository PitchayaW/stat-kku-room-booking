// Deploy as the spreadsheet owner. Only the trusted Streamlit server knows API_SECRET.
const TZ = 'Asia/Bangkok';
const BASE = ['Date','Room','Start','Duration','End','Propose','Description','Email','Name','Instructor/Advisor','Status','Notes'];
const EXTRA = ['Request ID','Participants','Advisor Email','Created At','Decision By','Decision At','Advisor Notification'];
const HEADERS = BASE.concat(EXTRA);
const props = () => PropertiesService.getScriptProperties();
const fail = message => { const err=new Error(message); err.bookingError=true; throw err; };
const norm = v => String(v == null ? '' : v).trim();
const hasOwn = (obj,key) => Object.prototype.hasOwnProperty.call(obj,key);
const email = v => norm(v).toLowerCase();
const validEmail = v => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
const fmt = (d, pattern) => Utilities.formatDate(d,TZ,pattern);
const now = () => fmt(new Date(),"yyyy-MM-dd'T'HH:mm:ss");
const safe = v => { const s=String(v == null ? '' : v); return /^[\s]*[=+\-@]/.test(s) || s.startsWith("'") ? "'"+s : s; };
function checkText(v,max,required) {
  const s=norm(v); if ((required && !s) || s.length>max) fail('Invalid text field.'); return s;
}
function db() {
  const id=props().getProperty('SPREADSHEET_ID'); if(!id) fail('Backend is not configured.');
  return SpreadsheetApp.openById(id);
}
function header(sheet,expected) {
  if(!sheet || expected.some((h,i)=>norm(sheet.getRange(1,i+1).getValue())!==h)) fail('Spreadsheet headers do not match the setup guide.');
}
// Run manually once from the Apps Script editor. Preserves A:L and existing records.
function setup() {
  const lock=LockService.getScriptLock(); lock.waitLock(30000);
  try {
    const ss=db(), sh=ss.getSheetByName('Booking'); header(sh,BASE);
    header(ss.getSheetByName('Rooms'),['Room','Capacity']);
    header(ss.getSheetByName('Instructor/Advisor'),['Name','Email']);
    if (ss.getSpreadsheetTimeZone()!==TZ) fail('Set spreadsheet timezone to Asia/Bangkok.');
    if(sh.getMaxColumns()<HEADERS.length) sh.insertColumnsAfter(sh.getMaxColumns(),HEADERS.length-sh.getMaxColumns());
    const range=sh.getRange(1,13,Math.max(1,sh.getLastRow()),EXTRA.length);
    const values=range.getValues(), formulas=range.getFormulas();
    EXTRA.forEach((h,i)=>{
      if(values[0][i]===h && !formulas[0][i]) return;
      if(values.some(r=>norm(r[i])) || formulas.some(r=>r[i])) fail('Metadata column '+(13+i)+' is occupied. Back up and resolve before setup.');
    });
    sh.getRange(1,13,1,EXTRA.length).setValues([EXTRA]); SpreadsheetApp.flush();
  } finally {lock.releaseLock();}
}
function constantEqual(a,b) {
  if(typeof a!=='string'||typeof b!=='string'||a.length!==b.length||b.length<32) return false;
  let diff=0; for(let i=0;i<a.length;i++) diff|=a.charCodeAt(i)^b.charCodeAt(i); return diff===0;
}
function json(obj){return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);}
function doPost(e) {
  let lock;
  try {
    const p=JSON.parse(e.postData.contents);
    if(!constantEqual(p.secret,props().getProperty('API_SECRET'))) return json({ok:false,error:'Unauthorized.'});
    const actor=email(p.actor); if(!validEmail(actor)) fail('Verified identity required.');
    const domains=norm(props().getProperty('ALLOWED_DOMAINS')).split(',').map(s=>s.trim().toLowerCase()).filter(Boolean);
    // Instructor addresses are also allowed if their exact address is in the directory.
    lock=LockService.getScriptLock(); if(!lock.tryLock(30000)) fail('System busy. Please retry.');
    const ss=db(), sh=ss.getSheetByName('Booking'); header(sh,HEADERS);
    const d=directories(ss);
    const isTeacher=Object.values(d.advisors).includes(actor);
    if(domains.length && !domains.includes(actor.split('@')[1]) && !isTeacher) fail('This account is not permitted to use the booking system.');
    const rows=bookings(sh,d);
    let data;
    if(p.action==='snapshot') data=snapshot(rows,d,actor,isTeacher);
    else if(p.action==='create') data=create(sh,rows,d,actor,p);
    else if(p.action==='decide') data=decide(sh,rows,d,actor,p,isTeacher);
    else if(p.action==='retry_email') data=retry(sh,rows,d,actor,p);
    else fail('Unknown action.');
    SpreadsheetApp.flush(); return json({ok:true,data});
  } catch(err) {
    // Do not return unexpected service exceptions, URLs or secrets to clients.
    const message=String(err.message||'');
    return json({ok:false,error:err.bookingError?message:'Booking service error. Contact the administrator.'});
  } finally {if(lock && lock.hasLock()) lock.releaseLock();}
}
function directories(ss){
  const rs=ss.getSheetByName('Rooms'), as=ss.getSheetByName('Instructor/Advisor');
  header(rs,['Room','Capacity']); header(as,['Name','Email']);
  const rooms=Object.create(null), advisors=Object.create(null);
  rs.getDataRange().getValues().slice(1).forEach(r=>{
    const k=norm(r[0]), n=Number(r[1]); if(!k)return;
    if(!Number.isInteger(n)||n<1||hasOwn(rooms,k)) fail('Invalid room directory.'); rooms[k]=n;
  });
  as.getDataRange().getValues().slice(1).forEach(r=>{
    const k=norm(r[0]), v=email(r[1]); if(!k&&!v)return;
    if(!k||!validEmail(v)||hasOwn(advisors,k)) fail('Invalid instructor directory (name/email must be unique by name).'); advisors[k]=v;
  });
  return {rooms,advisors};
}
function status(v){
  const s=norm(v).toLowerCase();
  if(['approved','approve','อนุมัติ'].includes(s))return 'Approved';
  if(['disapproved','disapprove','rejected','reject','ไม่อนุมัติ','cancelled','canceled','ยกเลิก'].includes(s))return 'Disapproved';
  return 'Pending'; // Unknown existing statuses conservatively reserve the slot.
}
function datePart(v){return v instanceof Date?fmt(v,'yyyy-MM-dd'):norm(v);}
function timePart(v){return v instanceof Date?fmt(v,'HH:mm'):norm(v).slice(0,5);}
function parseSlot(date,start,end){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!/^([01]\d|2[0-3]):[0-5]\d$/.test(start)||!/^([01]\d|2[0-3]):[0-5]\d$/.test(end)) fail('Invalid date or time format.');
  const d=new Date(date+'T00:00:00+07:00');
  if(isNaN(d.getTime())||fmt(d,'yyyy-MM-dd')!==date||end<=start) fail('Invalid booking interval; must be within one day.');
  return {date,start,end};
}
function bookings(sh,d){
  if(sh.getLastRow()<2)return [];
  const data=sh.getRange(2,1,sh.getLastRow()-1,HEADERS.length).getValues();
  return data.map((r,i)=>({row:i+2,date:datePart(r[0]),room:norm(r[1]),start:timePart(r[2]),end:timePart(r[4]),purpose:norm(r[5]),description:norm(r[6]),email:email(r[7]),name:norm(r[8]),advisor:norm(r[9]),status:status(r[10]),notes:norm(r[11]),id:norm(r[12]),participants:r[13]||'',advisor_email:email(r[14])||d.advisors[norm(r[9])]||'',notification:norm(r[18]),startDate:r[2] instanceof Date?datePart(r[2]):'',endDate:r[4] instanceof Date?datePart(r[4]):''})).filter(r=>r.room);
}
function publicRecord(r){return {date:r.date,room:r.room,start:r.start,end:r.end,status:r.status};}
function privateRecord(r){const {row,advisor_email,startDate,endDate,...rest}=r;return rest;}
function snapshot(rows,d,actor,isTeacher){
  return {rooms:Object.entries(d.rooms).map(([room,capacity])=>({room,capacity})),advisors:Object.keys(d.advisors),is_teacher:isTeacher,
    schedule:rows.filter(r=>r.status!=='Disapproved').map(publicRecord),mine:rows.filter(r=>r.email===actor).map(privateRecord),
    assigned:isTeacher?rows.filter(r=>r.advisor_email===actor && d.advisors[r.advisor]===actor).map(privateRecord):[]};
}
function overlaps(a,b){return a.date===b.date && a.room===b.room && a.start<b.end && b.start<a.end;}
function checkConflict(rows,target,exclude){
  for(const r of rows){
    if(r.room!==target.room||r.status==='Disapproved'||r.id===exclude && exclude)continue;
    // Legacy entries with malformed time or cross-day interval need admin cleanup.
    try{parseSlot(r.date,r.start,r.end); if(r.startDate && r.startDate!=='1899-12-30' && r.startDate!==r.date) throw Error(); if(r.endDate && r.startDate && r.endDate!==r.startDate) throw Error();}
    catch(e){fail('Existing booking has an invalid interval for this room; contact the administrator.');}
    if(overlaps(r,target)) fail('Room is already reserved or awaiting approval for this interval.');
  }
}
function lookup(rows,id){const found=rows.filter(r=>r.id===id); if(found.length!==1)fail('Request ID not found or duplicated.'); return found[0];}
function create(sh,rows,d,actor,p){
  const id=norm(p.id); if(!/^[0-9a-f-]{36}$/i.test(id))fail('Invalid request ID.');
  const previous=rows.filter(r=>r.id===id);
  if(previous.length){const r=lookup(rows,id); if(r.email!==actor)fail('Request ID unavailable.');return {id,status:r.status,email_sent:r.notification==='Sent'};}
  const room=norm(p.room), advisor=norm(p.advisor), people=p.participants;
  if(!hasOwn(d.rooms,room))fail('Room not found.'); if(!hasOwn(d.advisors,advisor))fail('Advisor not found.');
  if(!Number.isInteger(people)||people<1||people>d.rooms[room])fail('Participants exceed room capacity or are invalid.');
  const slot=parseSlot(norm(p.date),norm(p.start),norm(p.end));
  if(new Date(slot.date+'T'+slot.start+':00+07:00')<=new Date())fail('Booking must start in the future.');
  const r={...slot,room,advisor,participants:people,email:actor,name:checkText(p.name,150,true),purpose:checkText(p.purpose,250,true),description:checkText(p.description,2000,false),id,status:'Pending',advisor_email:d.advisors[advisor],notification:'Not sent'};
  checkConflict(rows,r,'');
  const row=sh.getLastRow()+1; if(row>sh.getMaxRows())sh.insertRowsAfter(sh.getMaxRows(),1);
  const start=new Date(r.date+'T'+r.start+':00+07:00'), end=new Date(r.date+'T'+r.end+':00+07:00');
  const date=new Date(r.date+'T00:00:00+07:00');
  sh.getRange(row,1,1,HEADERS.length).setValues([[date,safe(room),start,(end-start)/86400000,'=C'+row+'+D'+row,safe(r.purpose),safe(r.description),safe(actor),safe(r.name),safe(advisor),'Pending','',id,people,safe(r.advisor_email),now(),'','','Not sent']]);
  sh.getRange(row,1).setNumberFormat('yyyy-mm-dd'); sh.getRange(row,3).setNumberFormat('yyyy-mm-dd hh:mm'); sh.getRange(row,4).setNumberFormat('[h]:mm:ss'); sh.getRange(row,5).setNumberFormat('yyyy-mm-dd hh:mm');
  SpreadsheetApp.flush(); r.row=row;
  return {id,status:'Pending',email_sent:notifyAdvisor(sh,r)};
}
function appUrl(){const u=norm(props().getProperty('APP_URL')).replace(/\/$/,'');if(!/^https:\/\/[a-zA-Z0-9.-]+(?::\d+)?$/.test(u))fail('Invalid app URL configuration.');return u;}
function notifyAdvisor(sh,r){
  let sent=false;
  try{MailApp.sendEmail({to:r.advisor_email,subject:'[STAT KKU] Room reservation approval requested',body:'A room reservation awaits your review.\nRoom: '+r.room+'\nDate: '+r.date+'\nTime: '+r.start+'–'+r.end+' ICT\nRequester: '+r.name+'\n\nSign in with your assigned Google account to approve or disapprove:\n'+appUrl()+'/?review='+encodeURIComponent(r.id)});sent=true;}catch(e){}
  sh.getRange(r.row,19).setValue(sent?'Sent':'Failed');return sent;
}
function retry(sh,rows,d,actor,p){
  const r=lookup(rows,norm(p.id)); if(r.email!==actor||r.status!=='Pending')fail('Only the requester may retry a pending notification.');
  if(r.advisor_email!==d.advisors[r.advisor])fail('Advisor directory changed. Contact the administrator.');
  if(r.notification==='Sent')return {email_sent:true};
  return {email_sent:notifyAdvisor(sh,r)};
}
function decide(sh,rows,d,actor,p,isTeacher){
  const r=lookup(rows,norm(p.id)), decision=norm(p.decision);
  if(!isTeacher||r.advisor_email!==actor||d.advisors[r.advisor]!==actor)fail('Only the assigned instructor may decide this request.');
  if(r.status!=='Pending')fail('Request already decided. Refresh the page.');
  if(!['Approved','Disapproved'].includes(decision))fail('Invalid decision.');
  if(decision==='Approved'){
    parseSlot(r.date,r.start,r.end);
    if(new Date(r.date+'T'+r.start+':00+07:00')<=new Date())fail('Booking has already started; it cannot be approved.');
    if(!hasOwn(d.rooms,r.room)||!Number.isInteger(Number(r.participants))||Number(r.participants)<1||Number(r.participants)>d.rooms[r.room])fail('Room capacity has changed or is invalid.');
    checkConflict(rows,r,r.id);
  }
  const notes=checkText(p.notes,1000,false);
  // Write status, notes and audit fields together, under the same script lock.
  const audit=sh.getRange(r.row,11,1,8).getValues()[0];
  audit[0]=decision;audit[1]=safe(notes);audit[4]=safe(audit[4]);audit[6]=safe(actor);audit[7]=now();
  sh.getRange(r.row,11,1,8).setValues([audit]); SpreadsheetApp.flush();
  let sent=false;
  try{if(validEmail(r.email)){MailApp.sendEmail({to:r.email,subject:'[STAT KKU] Booking '+decision,body:'Your reservation for '+r.room+' on '+r.date+' '+r.start+'–'+r.end+' ICT is '+decision+'.\nNotes: '+notes+'\n'+appUrl()});sent=true;}}catch(e){}
  return {status:decision,email_sent:sent};
}
