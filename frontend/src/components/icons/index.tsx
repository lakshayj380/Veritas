import { forwardRef, type ReactNode } from "react";
import {
  AlertCircle as BaseAlertCircle,
  ArrowLeft as BaseArrowLeft,
  ArrowRight as BaseArrowRight,
  Building2 as BaseBuilding2,
  Check as BaseCheck,
  CheckCircle2 as BaseCheckCircle2,
  ChevronDown as BaseChevronDown,
  ChevronLeft as BaseChevronLeft,
  ChevronRight as BaseChevronRight,
  CircleAlert as BaseCircleAlert,
  Clock as BaseClock,
  Clock3 as BaseClock3,
  Copy as BaseCopy,
  Eraser as BaseEraser,
  EyeOff as BaseEyeOff,
  FileDown as BaseFileDown,
  FileImage as BaseFileImage,
  FileJson as BaseFileJson,
  FileSpreadsheet as BaseFileSpreadsheet,
  FileType2 as BaseFileType2,
  FileUp as BaseFileUp,
  Files as BaseFiles,
  Fingerprint as BaseFingerprint,
  Flame as BaseFlame,
  GitBranch as BaseGitBranch,
  Info as BaseInfo,
  Link2 as BaseLink2,
  Loader2 as BaseLoader2,
  LogOut as BaseLogOut,
  Maximize2 as BaseMaximize2,
  Menu as BaseMenu,
  Minimize2 as BaseMinimize2,
  Minus as BaseMinus,
  MousePointerSquareDashed as BaseMousePointerSquareDashed,
  Phone as BasePhone,
  Play as BasePlay,
  Plus as BasePlus,
  Settings as BaseSettings,
  Sparkles as BaseSparkles,
  Trash2 as BaseTrash2,
  UserPlus as BaseUserPlus,
  X as BaseX,
  XCircle as BaseXCircle
} from "lucide-react";
import type { LucideIcon, LucideProps } from "lucide-react";

/* A coordinated set of softly filled pictograms. CurrentColor keeps each
   illustration legible in both themes and inside colored status controls. */
const artwork: Record<string, ReactNode> = {
  LayoutDashboard: <><path d="M3.5 4.3h7v7h-7zM13.5 4.3h7v4.5h-7zM13.5 11.8h7v7.9h-7zM3.5 14.3h7v5.4h-7z" fill="currentColor" opacity=".14" stroke="none"/><rect x="3.5" y="4.3" width="7" height="7" rx="1.8"/><rect x="13.5" y="4.3" width="7" height="4.5" rx="1.6"/><rect x="13.5" y="11.8" width="7" height="7.9" rx="1.8"/><rect x="3.5" y="14.3" width="7" height="5.4" rx="1.6"/></>,
  Activity: <><path d="M12 20.2S3.8 15.4 3.8 9.5a4.2 4.2 0 0 1 7.2-3l1 1 1-1a4.2 4.2 0 0 1 7.2 3c0 5.9-8.2 10.7-8.2 10.7Z" fill="currentColor" opacity=".13" stroke="none"/><path d="M3.8 11.8h4.1l1.5-3 2.5 6 1.8-3h6.5"/><path d="M5.2 15.2c2 3.1 6.8 5.6 6.8 5.6s7.9-4.2 8.2-10.4a4.2 4.2 0 0 0-7.2-3l-1 1-1-1a4.2 4.2 0 0 0-7.2 3"/></>,
  FileStack: <><path d="M7.5 4.3h8l3 3v12a1.7 1.7 0 0 1-1.7 1.7H7.5a1.7 1.7 0 0 1-1.7-1.7V6a1.7 1.7 0 0 1 1.7-1.7Z" fill="currentColor" opacity=".14" stroke="none"/><path d="M7.5 4.3h8l3 3v12a1.7 1.7 0 0 1-1.7 1.7H7.5a1.7 1.7 0 0 1-1.7-1.7V6a1.7 1.7 0 0 1 1.7-1.7Z"/><path d="M15.5 4.5v3h3M9 11h6.3M9 14h6.3M9 17h4M3.4 8.5v9.8"/></>,
  ClipboardCheck: <><rect x="5" y="4.2" width="14" height="17" rx="2.2" fill="currentColor" opacity=".14" stroke="none"/><rect x="5" y="4.2" width="14" height="17" rx="2.2"/><rect x="9" y="2.8" width="6" height="3.3" rx="1.4" fill="currentColor" opacity=".23" stroke="none"/><path d="M9 4.4h6M8.5 12l2.1 2.2 4.8-4.8M8.8 17.5h6.4"/></>,
  ShieldCheck: <><path d="M12 2.7 20 6v5.5c0 4.8-3.2 7.9-8 9.8-4.8-1.9-8-5-8-9.8V6Z" fill="currentColor" opacity=".14" stroke="none"/><path d="M12 2.7 20 6v5.5c0 4.8-3.2 7.9-8 9.8-4.8-1.9-8-5-8-9.8V6Z"/><path d="m8.4 11.9 2.3 2.4 4.9-5"/><path d="M6.5 7.8v2.4" opacity=".55"/></>,
  ShieldAlert: <><path d="M12 2.7 20 6v5.5c0 4.8-3.2 7.9-8 9.8-4.8-1.9-8-5-8-9.8V6Z" fill="currentColor" opacity=".14" stroke="none"/><path d="M12 2.7 20 6v5.5c0 4.8-3.2 7.9-8 9.8-4.8-1.9-8-5-8-9.8V6Z"/><path d="M12 7.4v5.1M12 16h.01"/></>,
  Users: <><circle cx="9" cy="8.1" r="3" fill="currentColor" opacity=".16" stroke="none"/><path d="M3.5 19.3v-1.1c0-2.7 2.4-4.6 5.5-4.6s5.5 1.9 5.5 4.6v1.1H3.5ZM12 8.1a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM15 5.5a2.8 2.8 0 0 1 0 5.5M16 14c2.6.3 4.5 1.9 4.5 4.2v1.1H17"/></>,
  UserRound: <><circle cx="12" cy="8" r="3.3" fill="currentColor" opacity=".16" stroke="none"/><circle cx="12" cy="8" r="3.3"/><path d="M5.5 20v-1c0-3 2.8-5.2 6.5-5.2s6.5 2.2 6.5 5.2v1Z"/></>,
  Bell: <><path d="M6.5 16.8h11l-1.3-2.1V10a4.2 4.2 0 0 0-8.4 0v4.7Z" fill="currentColor" opacity=".15" stroke="none"/><path d="M6.5 16.8h11l-1.3-2.1V10a4.2 4.2 0 0 0-8.4 0v4.7ZM10 19a2.2 2.2 0 0 0 4 0M12 4.4V3.2"/></>,
  Search: <><circle cx="10.4" cy="10.2" r="5.8" fill="currentColor" opacity=".12" stroke="none"/><circle cx="10.4" cy="10.2" r="5.8"/><path d="m14.8 14.6 4.7 4.7M8 8.3a3.3 3.3 0 0 1 3.4-1.4"/></>,
  UploadCloud: <><path d="M7.5 17.6H6.4a3.7 3.7 0 0 1-.3-7.4 5.9 5.9 0 0 1 11.2-1.1 4.2 4.2 0 0 1 .3 8.5h-1" fill="currentColor" opacity=".13" stroke="none"/><path d="M7.5 17.6H6.4a3.7 3.7 0 0 1-.3-7.4 5.9 5.9 0 0 1 11.2-1.1 4.2 4.2 0 0 1 .3 8.5h-1M12 20v-8.7m-3 3 3-3 3 3"/></>,
  FileText: <><path d="M6 3.3h8.4l3.6 3.5v12.6a1.5 1.5 0 0 1-1.5 1.5H6a1.5 1.5 0 0 1-1.5-1.5V4.8A1.5 1.5 0 0 1 6 3.3Z" fill="currentColor" opacity=".13" stroke="none"/><path d="M6 3.3h8.4l3.6 3.5v12.6a1.5 1.5 0 0 1-1.5 1.5H6a1.5 1.5 0 0 1-1.5-1.5V4.8A1.5 1.5 0 0 1 6 3.3ZM14.2 3.6v3.5h3.5M8 11h6.5M8 14h6.5M8 17h4.2"/></>,
  FileSearch: <><path d="M5.5 3.5h8l3 3v4M13.5 3.8v3h2.8M5.5 3.5A1.5 1.5 0 0 0 4 5v14a1.5 1.5 0 0 0 1.5 1.5h6"/><circle cx="15.3" cy="15.3" r="3.6" fill="currentColor" opacity=".15" stroke="none"/><circle cx="15.3" cy="15.3" r="3.6"/><path d="m18 18 2.4 2.4M7.4 10h4.7M7.4 13h3"/></>,
  ScanLine: <><path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><path d="M6.7 8.5h10.6v7H6.7z" fill="currentColor" opacity=".12" stroke="none"/><path d="M3.3 12h17.4M8 8.4h8M8 15.5h8"/></>,
  Scan: <><path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><rect x="7.3" y="7.3" width="9.4" height="9.4" rx="2.5" fill="currentColor" opacity=".15" stroke="none"/><path d="M12 8.8v6.4M8.8 12h6.4"/></>,
  Layers: <><path d="m12 3.4 8 4.4-8 4.4-8-4.4Z" fill="currentColor" opacity=".16" stroke="none"/><path d="m12 3.4 8 4.4-8 4.4-8-4.4ZM4 11.8l8 4.4 8-4.4M4 15.8l8 4.4 8-4.4"/></>,
  Download: <><path d="M5 15.2v2.5c0 1 .8 1.8 1.8 1.8h10.4c1 0 1.8-.8 1.8-1.8v-2.5" fill="currentColor" opacity=".12" stroke="none"/><path d="M5 15.2v2.5c0 1 .8 1.8 1.8 1.8h10.4c1 0 1.8-.8 1.8-1.8v-2.5M12 3.5v10.2m-3.2-3.1L12 14l3.2-3.4"/></>,
  LockKeyhole: <><rect x="5.5" y="10.1" width="13" height="10.2" rx="2.2" fill="currentColor" opacity=".16" stroke="none"/><rect x="5.5" y="10.1" width="13" height="10.2" rx="2.2"/><path d="M8 10.1V7.7a4 4 0 0 1 8 0v2.4M12 14v2.7"/></>,
  Lock: <><rect x="5.5" y="10.1" width="13" height="10.2" rx="2.2" fill="currentColor" opacity=".16" stroke="none"/><rect x="5.5" y="10.1" width="13" height="10.2" rx="2.2"/><path d="M8 10.1V7.7a4 4 0 0 1 8 0v2.4M12 14v2.7"/></>,
  CalendarDays: <><rect x="4" y="5.2" width="16" height="15" rx="2.2" fill="currentColor" opacity=".13" stroke="none"/><rect x="4" y="5.2" width="16" height="15" rx="2.2"/><path d="M8 3.3v3.6M16 3.3v3.6M4.2 9.4h15.6M8 13h2M14 13h2M8 16.6h2M14 16.6h2"/></>,
  MapPin: <><path d="M12 21s6.5-5.8 6.5-11a6.5 6.5 0 0 0-13 0c0 5.2 6.5 11 6.5 11Z" fill="currentColor" opacity=".14" stroke="none"/><path d="M12 21s6.5-5.8 6.5-11a6.5 6.5 0 0 0-13 0c0 5.2 6.5 11 6.5 11Z"/><circle cx="12" cy="10" r="2.2"/></>,
  IdCard: <><rect x="3.5" y="5" width="17" height="14" rx="2.3" fill="currentColor" opacity=".13" stroke="none"/><rect x="3.5" y="5" width="17" height="14" rx="2.3"/><circle cx="8.4" cy="10.5" r="1.7"/><path d="M5.8 16c.3-1.5 1.2-2.4 2.6-2.4s2.4.9 2.7 2.4M13.8 9.5h3.3M13.8 13h3.3M13.8 16h2"/></>,
  Database: <><ellipse cx="12" cy="5.5" rx="7.5" ry="2.6" fill="currentColor" opacity=".16" stroke="none"/><ellipse cx="12" cy="5.5" rx="7.5" ry="2.6"/><path d="M4.5 5.5v6c0 1.5 3.4 2.7 7.5 2.7s7.5-1.2 7.5-2.7v-6M4.5 11.5v6c0 1.5 3.4 2.7 7.5 2.7s7.5-1.2 7.5-2.7v-6"/></>,
  Moon: <><path d="M19.5 14.2A7.6 7.6 0 0 1 9.8 4.5 7.8 7.8 0 1 0 19.5 14.2Z" fill="currentColor" opacity=".16" stroke="none"/><path d="M19.5 14.2A7.6 7.6 0 0 1 9.8 4.5 7.8 7.8 0 1 0 19.5 14.2Z"/><path d="M16.8 5v2.5M15.5 6.3h2.6"/></>,
  Sun: <><circle cx="12" cy="12" r="4.1" fill="currentColor" opacity=".18" stroke="none"/><circle cx="12" cy="12" r="4.1"/><path d="M12 2.8v1.7M12 19.5v1.7M2.8 12h1.7M19.5 12h1.7M5.5 5.5l1.2 1.2m10.6 10.6 1.2 1.2m0-13-1.2 1.2M6.7 17.3l-1.2 1.2"/></>,
  Monitor: <><rect x="3.3" y="4.1" width="17.4" height="12.2" rx="2.1" fill="currentColor" opacity=".12" stroke="none"/><rect x="3.3" y="4.1" width="17.4" height="12.2" rx="2.1"/><path d="M8.5 20h7M12 16.3V20M7 12.8h10"/></>,
  KeyRound: <><circle cx="8.2" cy="9" r="4.2" fill="currentColor" opacity=".14" stroke="none"/><circle cx="8.2" cy="9" r="4.2"/><path d="m11.2 12 7.4 7.4 2-2-1.8-1.8-1.2 1.2-1.8-1.8 1.2-1.2-2.7-2.7M7.1 8.2h.01"/></>,
  Eye: <><path d="M2.8 12s3.2-5.6 9.2-5.6 9.2 5.6 9.2 5.6-3.2 5.6-9.2 5.6S2.8 12 2.8 12Z" fill="currentColor" opacity=".12" stroke="none"/><path d="M2.8 12s3.2-5.6 9.2-5.6 9.2 5.6 9.2 5.6-3.2 5.6-9.2 5.6S2.8 12 2.8 12Z"/><circle cx="12" cy="12" r="2.6"/></>,
};

const fallbackIcons: Partial<Record<string, LucideIcon>> = {
  AlertCircle: BaseAlertCircle,
  ArrowLeft: BaseArrowLeft,
  ArrowRight: BaseArrowRight,
  Building2: BaseBuilding2,
  Check: BaseCheck,
  CheckCircle2: BaseCheckCircle2,
  ChevronDown: BaseChevronDown,
  ChevronLeft: BaseChevronLeft,
  ChevronRight: BaseChevronRight,
  CircleAlert: BaseCircleAlert,
  Clock: BaseClock,
  Clock3: BaseClock3,
  Copy: BaseCopy,
  Eraser: BaseEraser,
  EyeOff: BaseEyeOff,
  FileDown: BaseFileDown,
  FileImage: BaseFileImage,
  FileJson: BaseFileJson,
  FileSpreadsheet: BaseFileSpreadsheet,
  FileType2: BaseFileType2,
  FileUp: BaseFileUp,
  Files: BaseFiles,
  Fingerprint: BaseFingerprint,
  Flame: BaseFlame,
  GitBranch: BaseGitBranch,
  Info: BaseInfo,
  Link2: BaseLink2,
  Loader2: BaseLoader2,
  LogOut: BaseLogOut,
  Maximize2: BaseMaximize2,
  Menu: BaseMenu,
  Minimize2: BaseMinimize2,
  Minus: BaseMinus,
  MousePointerSquareDashed: BaseMousePointerSquareDashed,
  Phone: BasePhone,
  Play: BasePlay,
  Plus: BasePlus,
  Settings: BaseSettings,
  Sparkles: BaseSparkles,
  Trash2: BaseTrash2,
  UserPlus: BaseUserPlus,
  X: BaseX,
  XCircle: BaseXCircle
};

const simpleControls = new Set(["ArrowLeft", "ArrowRight", "Check", "ChevronDown", "ChevronLeft", "ChevronRight", "Loader2", "Maximize2", "Menu", "Minimize2", "Minus", "Plus", "X"]);
function pictogram(name: string): LucideIcon {
  const Base = fallbackIcons[name];
  const Drawing = artwork[name];
  const Icon = forwardRef<SVGSVGElement, LucideProps>(({ size = 24, color = "currentColor", strokeWidth = 1.75, absoluteStrokeWidth, className, children, ...props }, ref) => {
    if (!Drawing && Base && simpleControls.has(name)) return <Base ref={ref} size={size} color={color} strokeWidth={strokeWidth} absoluteStrokeWidth={absoluteStrokeWidth} className={className} {...props}>{children}</Base>;
    const stroke = absoluteStrokeWidth && Number(size) ? Number(strokeWidth) * 24 / Number(size) : strokeWidth;
    return <svg ref={ref} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden={props["aria-label"] ? undefined : true} {...props}>
      {Drawing ?? (Base && <><rect x="3.2" y="3.2" width="17.6" height="17.6" rx="5.2" fill="currentColor" opacity=".08" stroke="none"/><Base x="0" y="0" width="24" height="24" color={color} strokeWidth={stroke} aria-hidden="true" /></>)}
      {children}
    </svg>;
  });
  Icon.displayName = `Pictogram${name}`;
  return Icon;
}

export const Activity = pictogram("Activity");
export const AlertCircle = pictogram("AlertCircle");
export const ArrowLeft = pictogram("ArrowLeft");
export const ArrowRight = pictogram("ArrowRight");
export const Bell = pictogram("Bell");
export const Building2 = pictogram("Building2");
export const CalendarDays = pictogram("CalendarDays");
export const Check = pictogram("Check");
export const CheckCircle2 = pictogram("CheckCircle2");
export const ChevronDown = pictogram("ChevronDown");
export const ChevronLeft = pictogram("ChevronLeft");
export const ChevronRight = pictogram("ChevronRight");
export const CircleAlert = pictogram("CircleAlert");
export const ClipboardCheck = pictogram("ClipboardCheck");
export const Clock = pictogram("Clock");
export const Clock3 = pictogram("Clock3");
export const Copy = pictogram("Copy");
export const Database = pictogram("Database");
export const Download = pictogram("Download");
export const Eraser = pictogram("Eraser");
export const Eye = pictogram("Eye");
export const EyeOff = pictogram("EyeOff");
export const FileDown = pictogram("FileDown");
export const FileImage = pictogram("FileImage");
export const FileJson = pictogram("FileJson");
export const FileSearch = pictogram("FileSearch");
export const FileSpreadsheet = pictogram("FileSpreadsheet");
export const FileStack = pictogram("FileStack");
export const FileText = pictogram("FileText");
export const FileType2 = pictogram("FileType2");
export const FileUp = pictogram("FileUp");
export const Files = pictogram("Files");
export const Fingerprint = pictogram("Fingerprint");
export const Flame = pictogram("Flame");
export const GitBranch = pictogram("GitBranch");
export const IdCard = pictogram("IdCard");
export const Info = pictogram("Info");
export const KeyRound = pictogram("KeyRound");
export const Layers = pictogram("Layers");
export const LayoutDashboard = pictogram("LayoutDashboard");
export const Link2 = pictogram("Link2");
export const Loader2 = pictogram("Loader2");
export const Lock = pictogram("Lock");
export const LockKeyhole = pictogram("LockKeyhole");
export const LogOut = pictogram("LogOut");
export const MapPin = pictogram("MapPin");
export const Maximize2 = pictogram("Maximize2");
export const Menu = pictogram("Menu");
export const Minimize2 = pictogram("Minimize2");
export const Minus = pictogram("Minus");
export const Monitor = pictogram("Monitor");
export const Moon = pictogram("Moon");
export const MousePointerSquareDashed = pictogram("MousePointerSquareDashed");
export const Phone = pictogram("Phone");
export const Play = pictogram("Play");
export const Plus = pictogram("Plus");
export const Scan = pictogram("Scan");
export const ScanLine = pictogram("ScanLine");
export const Search = pictogram("Search");
export const Settings = pictogram("Settings");
export const ShieldAlert = pictogram("ShieldAlert");
export const ShieldCheck = pictogram("ShieldCheck");
export const Sparkles = pictogram("Sparkles");
export const Sun = pictogram("Sun");
export const Trash2 = pictogram("Trash2");
export const UploadCloud = pictogram("UploadCloud");
export const UserPlus = pictogram("UserPlus");
export const UserRound = pictogram("UserRound");
export const Users = pictogram("Users");
export const X = pictogram("X");
export const XCircle = pictogram("XCircle");
