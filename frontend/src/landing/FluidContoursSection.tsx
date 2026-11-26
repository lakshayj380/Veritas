import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { ArrowRight, Upload, ScanLine, ClipboardCheck, ShieldCheck, Download } from 'lucide-react';

const stages = [
  ['Upload', 'Bring a healthcare record into the workspace.', Upload],
  ['Detect', 'Identify sensitive information in the record.', ScanLine],
  ['Review', 'Inspect the findings with a human reviewer.', ClipboardCheck],
  ['Approve', 'Approve the protected result for release.', ShieldCheck],
  ['Download', 'Download the approved protected record.', Download],
] as const;

export default function FluidContoursSection() {
  const stagesRef = useRef<HTMLDivElement>(null);
  const [entered, setEntered] = useState(false);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const element = stagesRef.current;
    if (!element) return;
    if (!('IntersectionObserver' in window)) {
      setEntered(true);
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(([entry]) => {
      setVisible(entry.isIntersecting);
      if (entry.isIntersecting) setEntered(true);
    }, { threshold: .1, rootMargin: '0px 0px -8% 0px' });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return <section className="flow" id="how-it-works">
    <div className="flow-content">
      <div className="flow-heading">
        <h2>Let information flow.<br/><em>Keep identities protected.</em></h2>
        <p>A structured approach to identifying, reviewing and protecting sensitive information throughout the healthcare document lifecycle.</p>
      </div>
      <div ref={stagesRef} className={`flow-stages${entered ? ' has-entered' : ''}${visible ? ' is-visible' : ''}`}>
        {stages.map(([title, body, Icon], i) => <article key={title} style={{ '--stage-index': i } as CSSProperties}>
          <div className="stage-icon"><Icon size={19}/></div>
          <span>0{i + 1}</span><h3>{title}</h3><p>{body}</p>
          <div className={`stage-demo stage-demo-${i}`} aria-hidden="true">
            <div className="stage-tray" />
            <div className="stage-sheet"><i/><i/><i/><div className="stage-scan" /></div>
            <div className="stage-badge"><Icon size={13}/></div>
            <span className="stage-demo-label">{['Uploading', 'Scanning', 'Checking', 'Approved', 'Downloaded'][i]}</span>
          </div>
          {i < stages.length - 1 && <span className="stage-link" aria-hidden="true"><ArrowRight size={16}/></span>}
        </article>)}
      </div>
    </div>
  </section>;
}
