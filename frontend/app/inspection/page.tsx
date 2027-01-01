"use client";
import { useEffect, useRef, useState } from "react";
import { getRiskPresentation } from "../risk-assessment.mjs";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
type Inspection = {public_id:string;category:string;inspection_mode:"raw"|"slabbed";card_name:string|null;status:string;risk_level:string;risk_score:number|null;quality_report:any;limitations:string[];created_at:string};

function UploadTile({title,subtitle,file,onChange}: {title:string;subtitle:string;file:File|null;onChange:(f:File|null)=>void}) {
  return <label className="upload-tile">
    <span className="upload-icon">↥</span>
    <strong>{title}</strong>
    <span className="upload-subtitle">{subtitle}</span>
    <span className="upload-action">{file ? "Replace image" : "Choose image"}</span>
    <span className="file-name">{file ? file.name : "JPG, PNG or WebP"}</span>
    <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" onChange={e=>onChange(e.target.files?.[0]||null)}/>
  </label>;
}

function RiskAssessmentSection({inspection}:{inspection:Inspection}) {
  const view=getRiskPresentation(inspection);
  const qualityReport=inspection.quality_report||{};
  const quality=view.quality;
  const market=view.marketplace;
  const listings=Array.isArray(market?.listings)?market.listings:[];
  const qualityReasons=Array.isArray(quality?.reasons)?quality.reasons:[];
  const sides=[["Front",qualityReport.front],["Back",qualityReport.back]] as const;
  const sellers=listings.filter((item:any)=>item.seller_feedback_percentage!==null&&item.seller_feedback_percentage!==undefined||item.seller_feedback_score!==null&&item.seller_feedback_score!==undefined);

  return <section className={`risk-card ${view.className}`} aria-live="polite" aria-label={`Card risk assessment: ${view.label}`}>
    <div className="risk-card-head"><div><div className="eyebrow">CARD RISK ASSESSMENT</div><h3><span className="risk-icon" aria-hidden="true">{view.icon}</span>{view.label}</h3></div>{view.riskScore!==null&&<span className="risk-score">Risk score {view.riskScore}/100</span>}</div>
    <p className="risk-explanation">{view.explanation}</p>
    {view.riskScore!==null&&view.assessment?.risk_score_basis&&<p className="risk-score-note">{view.assessment.risk_score_basis}</p>}
    <div className="risk-meta"><span>Risk confidence: {view.assessment?.confidence_level||"not assessed"}</span><span>Image quality confidence: {quality?.confidence||"not available"}</span></div>

    <div className="risk-subsection"><b>Image quality</b>
      {quality&&<p className="evidence-summary">{quality.status||"Quality status not returned"}</p>}{sides.some(([,detail])=>detail)?<div className="quality-sides">{sides.map(([side,detail],index)=><div key={index}><b>{side}</b><span>{detail?.width&&detail?.height?`${detail.width} × ${detail.height}px`:"dimensions unavailable"}</span><span>{detail?.capture_quality||"capture status unavailable"}{detail?.blur_score!==undefined?` · blur ${detail.blur_score}`:""}{detail?.mean_brightness!==undefined?` · brightness ${detail.mean_brightness}`:""}{detail?.contrast_score!==undefined?` · contrast ${detail.contrast_score}`:""}</span><span>Card boundary: {detail?.card_quad_detected===true?"detected":detail?.card_cropped?"cropped":"not confirmed"}</span>{detail?.warnings?.length>0&&<ul>{detail.warnings.map((warning:string,i:number)=><li key={i}>{warning}</li>)}</ul>}</div>)}</div>:!quality&&<p className="evidence-summary">Image-quality details were not returned.</p>}{qualityReasons.length>0?<ul>{qualityReasons.map((reason:any,index:number)=><li key={index}>{reason.message}</li>)}</ul>:quality&&<p className="evidence-summary">No image-quality issues were returned.</p>}
    </div>

    <div className="risk-subsection"><b>OCR and card identification inconsistencies</b>{view.inconsistencies.length>0?<ul>{view.inconsistencies.map((item:any,index:number)=><li key={index}>{item.field}: provided “{item.provided}”; OCR suggested “{item.observed}”</li>)}</ul>:view.status==="NOT_ASSESSED"?<p className="evidence-summary">Not assessed.</p>:view.status==="RECAPTURE_REQUIRED"?<p className="evidence-summary">Authenticity evidence was not assessed because image capture needs attention.</p>:<p className="evidence-summary">No OCR/card metadata inconsistencies were returned.</p>}</div>
    {view.evidence.length>0&&<div className="risk-subsection"><b>Additional assessment evidence</b><ul>{view.evidence.map((item:any,index:number)=><li key={index}>{item.message||item.type?.replaceAll("_"," ")}</li>)}</ul></div>}

    <div className="risk-subsection"><b>Reference image similarity</b>{listings.length>0?<ul>{listings.map((item:any,index:number)=><li key={item.item_id||index}>{item.title||"Marketplace listing"}: {typeof item.image_similarity==="number"?`${Math.round(item.image_similarity*100)}% broad visual similarity`:"comparison unavailable"}</li>)}</ul>:<p className="evidence-summary">{view.status==="NOT_ASSESSED"?"Not assessed.":market?.reason||"No reference image comparison was returned."}</p>}</div>

    <div className="risk-subsection"><b>eBay listing findings</b>{market?.findings?.length>0?<ul>{market.findings.map((finding:any,index:number)=><li key={index}>{finding.message}</li>)}</ul>:<p className="evidence-summary">{market?.status==="available"?"No listing findings were returned.":market?.status?`Marketplace status: ${market.status}. ${market.reason||""}`:"Not assessed."}</p>}{listings.length>0&&<div className="listing-list">{listings.slice(0,5).map((item:any,index:number)=><div className="listing-item" key={item.item_id||index}><div><b>{item.title||"Untitled listing"}</b><small>Metadata match {typeof item.title_similarity==="number"?`${Math.round(item.title_similarity*100)}%`:"not available"} · Description {typeof item.description_similarity==="number"?`${Math.round(item.description_similarity*100)}% textual overlap`:"unavailable"}</small><small>{item.price?`Listed at ${item.price} ${item.currency||""}`:"Price unavailable"}</small></div>{item.url&&<a href={item.url} target="_blank" rel="noreferrer">View listing ↗</a>}</div>)}</div>}</div>

    <div className="seller-context"><b>Seller feedback context</b><p>Seller reputation is separate from card authenticity evidence. A highly rated seller does not prove a card is genuine.</p>{sellers.length>0?<ul>{sellers.slice(0,5).map((item:any,index:number)=><li key={item.item_id||index}>{item.title||"Listing"}: feedback {item.seller_feedback_percentage??"not provided"}{item.seller_feedback_percentage!==null&&item.seller_feedback_percentage!==undefined?"%":""} · {item.seller_feedback_score??"count unavailable"} ratings</li>)}</ul>:<span className="evidence-summary">Seller feedback was not available.</span>}</div>
  </section>;
}

export default function Home() {
  const [category,setCategory]=useState("sports");
  const [inspectionMode,setInspectionMode]=useState<"raw"|"slabbed">("raw");
  const [cardName,setCardName]=useState("");
  const [setName,setSetName]=useState("");
  const [cardNumber,setCardNumber]=useState("");
  const [front,setFront]=useState<File|null>(null);
  const [back,setBack]=useState<File|null>(null);
  const [result,setResult]=useState<Inspection|null>(null);
  const [history,setHistory]=useState<Inspection[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [cameraSide,setCameraSide]=useState<"front"|"back"|null>(null);
  const videoRef=useRef<HTMLVideoElement>(null);
  const streamRef=useRef<MediaStream|null>(null);

  async function refresh(){try{const r=await fetch(`${API}/inspections`);if(r.ok)setHistory(await r.json());}catch{}}
  useEffect(()=>{refresh();return()=>{streamRef.current?.getTracks().forEach(t=>t.stop());};},[]);
  async function startCamera(side:"front"|"back"){
    setError("");
    try{
      const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"}},audio:false});
      streamRef.current=stream;setCameraSide(side);
      setTimeout(()=>{if(videoRef.current){videoRef.current.srcObject=stream;videoRef.current.play();}},80);
    }catch{setError("Camera permission was denied or no camera is available. Use file upload instead.");}
  }
  function stopCamera(){streamRef.current?.getTracks().forEach(t=>t.stop());streamRef.current=null;setCameraSide(null);}
  function capture(){
    if(!videoRef.current)return;
    const v=videoRef.current,canvas=document.createElement("canvas");
    canvas.width=v.videoWidth;canvas.height=v.videoHeight;
    canvas.getContext("2d")?.drawImage(v,0,0);
    canvas.toBlob(blob=>{if(blob){const file=new File([blob],`${cameraSide}.jpg`,{type:"image/jpeg"});cameraSide==="front"?setFront(file):setBack(file);stopCamera();}},"image/jpeg",0.92);
  }
  async function submit(e:React.FormEvent){
    e.preventDefault();setError("");setResult(null);
    if(!front||!back){setError("Please provide both front and back images.");return;}
    const data=new FormData();data.append("category",category);data.append("inspection_mode",inspectionMode);data.append("card_name",cardName);data.append("set_name",setName);data.append("card_number",cardNumber);data.append("front",front);data.append("back",back);
    setBusy(true);
    try{const r=await fetch(`${API}/inspections`,{method:"POST",body:data});const body=await r.json();if(!r.ok)throw new Error(body.detail||"Inspection could not be created.");setResult(body);refresh();}
    catch(err:any){setError(err.message||"Could not connect to the API.");}
    finally{setBusy(false);}
  }
  return <main className="shell inspection-shell">
    <aside className="sidebar inspection-sidebar">
      <a className="dash-brand" href="/"><span className="brand-symbol">C</span><span>CardGrade <em>AI</em><small>INTELLIGENCE PLATFORM</small></span></a>
      <div className="nav-label">WORKSPACE</div>
      <nav>
        <a className="nav-link" href="/"><span className="dash-icon" aria-hidden="true">⌂</span>Dashboard</a>
        <a className="nav-link active" href="/inspection"><span className="dash-icon" aria-hidden="true">◈</span>Card Inspection</a>
      </nav>
      <div className="sidebar-bottom"><div className="plan-card"><div className="plan-mark">✦</div><b>Inspection workspace</b><p>Review card images, evidence and prior inspection records.</p><a href="/">Back to dashboard <span>↗</span></a></div><div className="user-row"><div className="avatar">CG</div><div><b>CardGrade User</b><small>Local workspace</small></div></div></div>
    </aside>
    <header className="topbar">
      <a className="brand" href="/"><span className="brand-mark">CG</span><span>CardGrade <em>AI</em></span></a>
      <div className="topbar-right"><a className="back-to-dashboard" href="/">← Dashboard</a><span className="live-dot"/> LOCAL WORKSPACE <span className="top-divider"/> <span className="version">MVP · 0.1</span></div>
    </header>
    <section className="hero">
      <div><div className="eyebrow">CARD INTELLIGENCE PLATFORM</div><h1>Inspect with <span>confidence.</span></h1><p>Capture card details, review image quality and build a reliable inspection record.</p></div>
      <div className="hero-chip"><span className="chip-icon">✦</span><div><b>Inspection workspace</b><small>Sports · Pokémon · TCG</small></div></div>
    </section>
    <div className="content-grid">
      <form className="panel form-panel" onSubmit={submit}>
        <div className="section-heading"><div><div className="eyebrow">01 / NEW RECORD</div><h2>Start an inspection</h2><p>Choose the card type and add clear front and back images.</p></div><span className="step-pill">STEP 01</span></div>
        <div className="field-grid">
          <div className="field"><label>Card category</label><select value={category} onChange={e=>setCategory(e.target.value)}><option value="sports">Sports cards</option><option value="pokemon_tcg">Pokémon / TCG</option><option value="other_tcg">Other TCG</option></select></div>
          <div className="field"><label>Inspection mode</label><select value={inspectionMode} onChange={e=>setInspectionMode(e.target.value as "raw"|"slabbed")}><option value="raw">Raw / ungraded</option><option value="slabbed">Graded / slabbed</option></select></div>
        </div>
        <div className="mode-note"><span className="mode-note-icon">{inspectionMode==="raw"?"◇":"▣"}</span><span>{inspectionMode==="raw"?"Raw card: capture the card outside its protective holder. Include all four corners and edges.":"Slabbed card: capture the full case, grading label and card. Avoid glare on the plastic."}</span></div>
        <div className="subheading"><span>Card details</span><small>OPTIONAL · CAN BE ADDED LATER</small></div>
        <div className="field-grid three">
          <div className="field"><label>Player / character</label><input value={cardName} onChange={e=>setCardName(e.target.value)} placeholder="e.g. Charles Barkley"/></div>
          <div className="field"><label>Set / series</label><input value={setName} onChange={e=>setSetName(e.target.value)} placeholder="e.g. 1988 Fleer"/></div>
          <div className="field"><label>Card number</label><input value={cardNumber} onChange={e=>setCardNumber(e.target.value)} placeholder="e.g. #85"/></div>
        </div>
        <div className="subheading"><span>Card photographs</span><small>2 IMAGES REQUIRED</small></div>
        <div className="upload-grid">
          <UploadTile title="Front of card" subtitle="Straight-on view · full card visible" file={front} onChange={setFront}/>
          <UploadTile title="Back of card" subtitle="Text and edges clearly visible" file={back} onChange={setBack}/>
        </div>
        <div className="camera-row"><span>Prefer your camera?</span><button className="button secondary small" type="button" onClick={()=>startCamera("front")}>◎ Capture front</button><button className="button secondary small" type="button" onClick={()=>startCamera("back")}>◎ Capture back</button></div>
        {cameraSide&&<div className="camera-box"><div className="camera-title">Capturing {cameraSide} side</div><video ref={videoRef} className="preview" playsInline muted/><div className="camera-actions"><button className="button primary" type="button" onClick={capture}>Capture photo</button><button className="button secondary" type="button" onClick={stopCamera}>Cancel</button></div></div>}
        {error&&<p role="alert" className="error-box">{error}</p>}
        <div className="submit-row"><span className="secure-note">⌑ Images are processed by your local API</span><button className="button primary submit-button" disabled={busy}>{busy?"Creating record…":"Create inspection  →"}</button></div>
      </form>
      <aside className="side-column">
        <section className="panel side-panel"><div className="eyebrow">INSPECTION GUIDE</div><h3>Better captures.<br/>Better evidence.</h3><div className="guide-item"><span>01</span><div><b>Use even lighting</b><small>Avoid reflections, shadows and flash glare.</small></div></div><div className="guide-item"><span>02</span><div><b>Keep the full card visible</b><small>Include all corners, borders and the slab label.</small></div></div><div className="guide-item"><span>03</span><div><b>Capture both sides</b><small>Make sure small text is readable.</small></div></div></section>
        <section className="panel side-panel status-panel"><div className="eyebrow">CURRENT CAPABILITIES</div><h3>Evidence review</h3><div className="capability"><span className="cap-dot good"/> Blur, lighting and boundary checks</div><div className="capability"><span className="cap-dot good"/> OCR identification suggestions</div><div className="capability"><span className="cap-dot pending"/> Optional eBay reference search</div><div className="disclaimer">Risk screening is not physical card authentication.</div></section>
      </aside>
    </div>
    {result&&<section className="panel result-panel"><div className="result-head"><div><div className="eyebrow">INSPECTION CREATED</div><h2>Capture report</h2></div><span className="status">{result.status}</span></div><div className="result-stats"><div><small>REFERENCE ID</small><b>{result.public_id}</b></div><div><small>INSPECTION MODE</small><b>{result.inspection_mode==="slabbed"?"Graded / slabbed":"Raw / ungraded"}</b></div><div><small>RISK ASSESSMENT</small><b>{getRiskPresentation(result).label}</b></div></div>
      <RiskAssessmentSection inspection={result}/>
      <h3>Card identification suggestions</h3>
      {result.quality_report?.identification ? <div className="identification-grid">
        <div><small>PLAYER / CHARACTER</small><b>{result.quality_report.identification.suggested_card_name || "Not detected"}</b></div>
        <div><small>YEAR</small><b>{result.quality_report.identification.suggested_year || "Not detected"}</b></div>
        <div><small>SET / MANUFACTURER</small><b>{result.quality_report.identification.suggested_set_or_manufacturer || "Not detected"}</b></div>
        <div><small>CARD NUMBER</small><b>{result.quality_report.identification.suggested_card_number || "Not detected"}</b></div>
        {result.inspection_mode==="slabbed"&&<><div><small>GRADING COMPANY TEXT</small><b>{result.quality_report.identification.grading_company_text || "Not detected"}</b></div><div><small>CERTIFICATION TEXT</small><b>{result.quality_report.identification.certification_number_text || "Not detected"}</b></div></>}
        <p className="disclaimer">These are OCR-based suggestions. Review and correct them; they do not prove card or slab authenticity.</p>
      </div> : <p>Identification data is not available for this record.</p>}
      <details><summary>View full OCR and capture-quality output</summary><pre>{JSON.stringify(result.quality_report,null,2)}</pre></details>
      <p className="disclaimer">This is evidence-based risk screening. No result establishes that a physical card or grading slab is authentic.</p></section>}
    <section className="panel history-panel"><div className="section-heading"><div><div className="eyebrow">YOUR WORKSPACE</div><h2>Recent inspections</h2><p>Previously submitted card inspection records.</p></div><span className="count-pill">{history.length} RECORDS</span></div>{history.length===0?<div className="empty-state"><span>▤</span><b>No inspections yet</b><p>Your submitted inspections will appear here.</p></div>:<div className="history-list">{history.map(x=><div className="history-item" key={x.public_id}><span className="history-icon">▧</span><div className="history-main"><b>{x.card_name||"Unidentified card"}</b><small>{x.category} · {x.inspection_mode==="slabbed"?"Slabbed":"Raw"} · {new Date(x.created_at).toLocaleString()}</small></div><span className="history-status">{x.status}</span><code>{x.public_id}</code></div>)}</div>}</section>
    <footer>CAR GRADE AI <span>·</span> AUTHENTICITY SCREENING WORKSPACE <span>·</span> FOR RESEARCH AND PROTOTYPING</footer>
  </main>;
}
