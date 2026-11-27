import React,{useEffect,useRef,useState} from 'react';
import{createRoot}from'react-dom/client';
import{createPortal}from'react-dom';
import{ShieldCheck,ArrowRight,Play,Menu,X,LockKeyhole,LayoutDashboard,Activity,Files,ClipboardCheck,Shield,Users,Settings,ScanLine,Check,FileText,Upload,ChevronDown,Sun,Moon,Monitor}from'lucide-react';
import '@fontsource/inter/400.css';import '@fontsource/inter/500.css';import '@fontsource/inter/600.css';import '@fontsource/inter/700.css';import '@fontsource/jetbrains-mono/400.css';
import ParticleFormationHero from './ParticleFormationHero';import FluidContoursSection from './FluidContoursSection';import GlobalWaveBackground from './GlobalWaveBackground';import './style.css';
const appUrl='/login';const links=[['Product','product'],['Features','features'],['How It Works','how-it-works'],['Security','security']];
function Brand(){return <a href="#top" className="brand"><ShieldCheck size={27} strokeWidth={1.65}/><span>MedSecure</span></a>}
function HeaderBrand(){
  const [scrolled,setScrolled]=useState(()=>window.scrollY>20);
  useEffect(()=>{const update=()=>setScrolled(window.scrollY>20);window.addEventListener('scroll',update,{passive:true});return()=>window.removeEventListener('scroll',update)},[]);
  return <><div className="nav-brand-slot" aria-hidden="true"/>{createPortal(<div className={'header-brand-float'+(scrolled?' is-scrolled':'')}><Brand/></div>,document.getElementById('floating-brand-root')!)}</>;
}

function Button({children,href,secondary=false}:{children:React.ReactNode;href:string;secondary?:boolean}){return <a className={'button '+(secondary?'secondary':'primary')} href={href}>{children}<span>{secondary?<Play size={12} fill="currentColor"/>:<ArrowRight size={16}/>}</span></a>}
const dashNames=['Overview','Live Analysis','Documents','Review Queue','Security Centre','Team'];const dashIcons=[LayoutDashboard,Activity,Files,ClipboardCheck,Shield,Users,Settings];
const views:Record<string,{sub:string;columns:string[];rows:string[][]}>={Overview:{sub:'Here is where every record is right now.',columns:['RECORD','STATUS'],rows:[['Discharge summary.pdf','Needs review'],['Clinical notes.txt','Ready to approve'],['Patient record.pdf','Released']]},'Live Analysis':{sub:'Inspect detected information in a sample note.',columns:['DETECTED ENTITY','CATEGORY'],rows:[['Sample Patient','Patient name'],['+91 XXXXX XXXXX','Phone'],['XXXX XXXX XXXX','Identifier']]},Documents:{sub:'Manage records in the workspace.',columns:['RECORD','STATUS'],rows:[['Discharge summary.pdf','Needs review'],['Clinical notes.txt','Processing'],['Patient record.pdf','Released']]},'Review Queue':{sub:'Findings waiting for a human decision.',columns:['FINDING','REVIEW'],rows:[['Patient name','Needs review'],['Phone number','Needs review'],['Address','Reviewed']]},'Security Centre':{sub:'A view of workspace security activity.',columns:['ACTIVITY','STATUS'],rows:[['Sign in activity','Recorded'],['Review activity','Recorded'],['Document release','Recorded']]},Team:{sub:'People and responsibilities in the workspace.',columns:['TEAM MEMBER','ROLE'],rows:[['Sample reviewer','Reviewer'],['Sample officer','Privacy officer'],['Sample member','Uploader']]}};
function Dashboard({active='Overview'}:{active?:string}){const v=views[active];return <div className="dashboard"><div className="browser"><div className="dots"><i/><i/><i/></div><div className="address"><LockKeyhole size={11}/> MedSecure workspace</div><span>SAMPLE DATA</span></div><div className="dash-body"><aside className="dash-side"><div className="dash-brand"><ShieldCheck size={23}/> MedSecure</div>{[...dashNames,'Settings'].map((s,i)=>{const Icon=dashIcons[i];return <div key={s} className={'dash-nav '+(s===active?'selected':'')}><Icon size={15}/>{s}</div>})}</aside><div className="dash-main"><div className="dash-top"><span>WORKSPACE / {active.toUpperCase()}</span><span className="avatar">S</span></div><div className="dash-title"><div><small>YOUR WORKSPACE</small><h3>{active}</h3><p>{v.sub}</p></div><div className="dash-upload"><Upload size={12}/> Upload record</div></div><div className="dash-cards"><div><span>Needs review</span><strong>02</strong><small>Human review</small></div><div><span>Ready to approve</span><strong>01</strong><small>Awaiting approval</small></div><div><span>Released</span><strong>03</strong><small>Ready to download</small></div></div><div className="dash-table"><div className="dash-table-head"><h4>{active==='Overview'?'Recent records':active}</h4><span>Sample data</span></div><div className="table-label"><span>{v.columns[0]}</span><span>{v.columns[1]}</span></div>{v.rows.map(([name,status],i)=><div className="table-row" key={name}><div><span className="file-icon"><FileText size={14}/></span><b>{name}</b></div><em className={'status status'+i}>{status}</em></div>)}</div></div></div></div>}
function Demo(){const[step,setStep]=useState(0);const timers=useRef<number[]>([]);useEffect(()=>()=>timers.current.forEach(clearTimeout),[]);const run=()=>{setStep(1);timers.current=[window.setTimeout(()=>setStep(2),850),window.setTimeout(()=>setStep(3),1650),window.setTimeout(()=>setStep(4),2500)]};const fields=[['Patient','Sample Patient','[NAME REDACTED]'],['Phone','+91 XXXXX XXXXX','[PHONE REDACTED]'],['Aadhaar','XXXX XXXX XXXX','[ID REDACTED]'],['ABHA','XX XXXX XXXX XXXX','[ID REDACTED]']];return <section className="section demo waves-section" id="demo"><div className="section-head"><div><h2>See privacy in action.</h2></div><p>See how sensitive identifiers can be protected while the clinical context remains intact.</p></div><div className="demo-panel"><div className={'sample '+(step===1?'scanning':'')}><div className="sample-head"><span>Original record</span><small>SAMPLE DATA</small></div>{fields.map(([label,value])=><div className="sample-row" key={label}><span>{label}</span><mark className={step>=2?'highlight':''}>{value}</mark></div>)}<div className="clinical"><span>Clinical note</span><p>Patient reports mild fever and fatigue. A follow up consultation is recommended.</p></div></div><div className="sample result"><div className="sample-head"><span>Protected record</span><small>{step===4?'REVIEW READY':'PREVIEW'}</small></div>{fields.map(([label,value,redacted])=><div className="sample-row" key={label}><span>{label}</span><strong className={step>=3?'redacted':''}>{step>=3?redacted:value}</strong></div>)}<div className="clinical"><span>Clinical note</span><p>Patient reports mild fever and fatigue. A follow up consultation is recommended.</p></div>{step===4&&<div className="ready"><ShieldCheck size={16}/> Ready for human review</div>}</div></div><div className="demo-actions"><button className="button primary" onClick={step===4?()=>setStep(0):run} disabled={step>0&&step<4}>{step===4?'Reset sample':'Protect Sample Record'}<span><ArrowRight size={16}/></span></button></div></section>}
const features=[['Sensitive information detection','Identify personal identifiers in healthcare records and text.','Patient name   ·   Phone   ·   Aadhaar'],['Live text analysis','Inspect findings and protected text in the analysis workspace.','Patient:  Sample Patient'],['Document management','Upload and manage records in one workspace.','discharge summary.pdf  /  Review'],['Human verification','Inspect findings and make a decision before release.','Finding  /  Patient name  /  Review'],['Multilingual records','Work with English, Hindi and text in multiple languages.','Patient name   /   मरीज का नाम'],['Access by role','Organize responsibilities by user role.','Reviewer   ·   Privacy officer'],['Approval and release','Approve the protected result before downloading.','Review  →  Approve  →  Download']];
const themeOptions = [
  { value: 'light', label: 'Light', Icon: Sun },
  { value: 'dark', label: 'Dark', Icon: Moon },
  { value: 'system', label: 'System', Icon: Monitor },
] as const;

function ThemeControl({theme, setTheme}:{theme:string; setTheme:(theme:string)=>void}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const selected = themeOptions.find(option => option.value === theme) ?? themeOptions[0];
  const Icon = selected.Icon;
  useEffect(() => {
    if (!open) return;
    root.current?.querySelector<HTMLButtonElement>('[aria-checked="true"]')?.focus();
    const closeOutside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', closeOutside);
    return () => document.removeEventListener('pointerdown', closeOutside);
  }, [open]);
  const onMenuKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault(); setOpen(false); trigger.current?.focus(); return;
    }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const items = Array.from(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitemradio"]') ?? []);
    const current = items.indexOf(document.activeElement as HTMLButtonElement);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 :
      (current + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
    items[next]?.focus();
  };
  return <div className="theme-control" ref={root} onKeyDown={onMenuKeyDown}>
    <button ref={trigger} type="button" className="theme-trigger" aria-label={`Appearance: ${selected.label}`} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
      <Icon size={16} aria-hidden="true"/><span>{selected.label}</span><ChevronDown className="theme-chevron" size={14} aria-hidden="true"/>
    </button>
    {open && <div className="theme-menu" role="menu" aria-label="Appearance">
      <div className="theme-menu-label" aria-hidden="true">Appearance</div>
      {themeOptions.map(({value, label, Icon: OptionIcon}) => <button type="button" role="menuitemradio" aria-checked={theme === value} className="theme-option" key={value} onClick={() => {setTheme(value); setOpen(false); trigger.current?.focus();}}>
        <OptionIcon size={16} aria-hidden="true"/><span>{label}</span>{theme === value && <Check className="theme-check" size={15} aria-hidden="true"/>}
      </button>)}
    </div>}
  </div>;
}
function SecurityChecklist() {
  const list = useRef<HTMLUListElement>(null);
  const [entered, setEntered] = useState(false);
  useEffect(() => {
    const element = list.current;
    if (!element || !('IntersectionObserver' in window)) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setEntered(true); observer.disconnect(); }
    }, { threshold: .3 });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return <ul ref={list} className={entered ? 'security-checklist has-entered' : 'security-checklist'}>
    <li><Check size={17}/> Sensitive information identification</li>
    <li><Check size={17}/> Human verification and access by role</li>
    <li><Check size={17}/> Document approval and controlled release</li>
  </ul>;
}
function App(){const[menu,setMenu]=useState(false);const[theme,setTheme]=useState(()=>{try{return localStorage.getItem('medshield-appearance')||'system'}catch{return'light'}});const[tab,setTab]=useState('Overview');useEffect(()=>{const media=matchMedia('(prefers-color-scheme: dark)');const apply=()=>{document.documentElement.dataset.theme=theme==='system'?(media.matches?'dark':'light'):theme};apply();try{localStorage.setItem('medshield-appearance',theme)}catch{}media.addEventListener('change',apply);return()=>media.removeEventListener('change',apply)},[theme]);return <div id="top"><GlobalWaveBackground/><div className="hero-shell"><header className="nav"><HeaderBrand/><nav className={menu?'nav-links open':'nav-links'} aria-label="Main navigation">{links.map(([n,id])=><a href={'#'+id} key={id} onClick={()=>setMenu(false)}>{n}</a>)}<a className="mobile-only" href={appUrl}>Sign in</a></nav><div className="nav-actions"><ThemeControl theme={theme} setTheme={setTheme}/><a className="sign-in" href={appUrl}>Sign in</a><a className="nav-cta" href={appUrl}>Get Started</a><button className="menu-toggle" aria-label={menu?'Close navigation':'Open navigation'} aria-expanded={menu} onClick={()=>setMenu(!menu)}>{menu?<X/>:<Menu/>}</button></div></header><div className="hero-copy"><h1>Keep the knowledge.<br/><em>Protect the identity.</em></h1><p>Identify, review and protect sensitive information in healthcare records — while preserving the clinical information that matters.</p><div className="hero-actions"><Button href={appUrl}>Get Started</Button><Button href="#how-it-works" secondary>See How It Works</Button></div></div><div className="particle-area"><ParticleFormationHero/></div></div><main><section className="product-intro section" id="product"><div className="section-head"><div><h2>Clarity for every record.</h2></div></div><div className="dashboard-frame"><Dashboard/></div></section><section className="problem section waves-section"><div className="problem-grid"><h2>Healthcare records carry more than clinical information.</h2><div><p>Names, contact details and identifiers often sit alongside the information teams need to share and learn from.</p><p>MedSecure brings detection and human review into the same workflow, so sensitive details can be handled deliberately before a record is released.</p></div></div></section><FluidContoursSection/><Demo/><section className="section waves-section" id="features"><div className="section-head"><div><h2>Built for sensitive<br/>healthcare information.</h2></div><p>Purposeful tools for the people who handle records, from detection through review and release.</p></div><div className="features">{features.map(([title,body,detail],i)=><article className={'feature feature-'+i} key={title}><div className="feature-mini"><span>{i===0?<ScanLine size={19}/>:i===6?<Check size={19}/>:<FileText size={19}/>}</span><div>{detail}</div></div><h3>{title}</h3><p>{body}</p></article>)}</div></section><section className="section showcase waves-section"><div className="section-head"><div><h2>One workspace.<br/>Complete visibility.</h2></div><p>Explore the different parts of a workflow designed around sensitive information.</p></div><div className="tabs" role="tablist" aria-label="Product interface preview">{dashNames.map(n=><button role="tab" aria-selected={n===tab} className={n===tab?'active':''} onClick={()=>setTab(n)} key={n}>{n}</button>)}</div><div className="showcase-frame"><Dashboard active={tab}/></div></section><section className="section formats waves-section"><div><h2>Different records.<br/>One privacy workflow.</h2><p>The existing application accepts a range of healthcare documents and data. Processing depends on the record and configured tools.</p></div><div className="format-list">{['PDF documents','Clinical notes','Scans and photos','Forms','CSV and Excel','FHIR JSON','HL7 records','Multilingual text'].map(f=><div key={f}><FileText size={18}/>{f}</div>)}</div></section><section className="security-section waves-section" id="security"><div className="section security"><div><h2>Privacy should be<br/>part of every record.</h2><p>Protect sensitive identifiers through a structured, transparent review and approval workflow.</p><SecurityChecklist/></div><div className="security-art"><div className="paper paper-back"/><div className="paper paper-mid"/><div className="paper paper-front"><ShieldCheck size={46} strokeWidth={1.3}/><div className="paper-lines"><i/><i/><i/></div><span>REVIEWED FOR RELEASE</span></div></div></div></section><section className="final-cta waves-section"><div className="final-copy"><h2>Better privacy begins<br/>with every record.</h2><p>Identify sensitive information. Review with confidence. Share responsibly.</p><div className="hero-actions"><Button href={appUrl}>Get Started with MedSecure</Button><Button href={appUrl} secondary>Sign In</Button></div></div><div className="final-shield-space" aria-hidden="true"><ShieldCheck className="final-shield-fallback" strokeWidth={1.2}/></div></section></main><footer className="footer"><div><Brand/><p>Healthcare data privacy, built around sensitive information detection and controlled document protection.</p></div><div className="footer-links">{links.map(([n,id])=><a key={id} href={'#'+id}>{n}</a>)}<a href={appUrl}>Sign In</a><a href={appUrl}>Get Started</a></div><small>© {new Date().getFullYear()} MedSecure</small></footer></div>}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
