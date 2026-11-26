// Fictional records for the live playground. Aadhaar-format values are
// checksum-valid only so that the validator can be demonstrated.

export const SAMPLES: { key: string; label: string; text: string }[] = [
  {
    key: "discharge",
    label: "Messy discharge note",
    text: `CITY CARE HOSPITAL, LUCKNOW                     Dept. of Cardiology
Patient Name: Ram Kumar Sharma        Age/Sex: 54/M        UHID: CCH/2024/00871
S/o Late Shri Mohan Lal Sharma
Address: H.No 12, Gali No 4, Indira Nagar, Lucknow - 226016
Mob: +91 98765 4321O     Aadhaar: 2345 6789
0124
ABHA: 12-3456-7890-1234      ABHA address: ramsharma54@abdm

DOA: 12/03/2024      DOD: 18-Mar-24
Pt SHARMA, RAM K. admitted with retrosternal chest pain. Not a case of Parkinson disease.
राम शर्मा जी को ECG के लिए भेजा गया। बेटा: Rohit (9812345670) attendant hai.
Seen by Dr. Anita Rao (Cardiology), MCI Reg No 45821.
Mr Sharma advised Tab Ecosprin 75 mg OD. Email reports to ram.sharma54@gmail.com
PAN: ABCPS1234K          Signed: R.K.S.`,
  },
  {
    key: "hinglish",
    label: "Hinglish OPD slip",
    text: `OPD SLIP - Sunrise Clinic
Naam: Neha Gupta   umar 34 saal   Mobile no. 091234-56789
GUPTA NEHA ko 3 din se bukhar hai, platelet 45,000. Dengue NS1 positive.
Neha ji ko ORS aur paracetamol diya. Follow-up 05-Apr-24 ko.
Pata: Flat 3B, Sector 15, Noida - 201301
Husband: Suresh Gupta (attendant), contact 9988776655`,
  },
  {
    key: "devanagari",
    label: "Devanagari form",
    text: `रोगी का नाम: सुनीता देवी       उम्र 45 वर्ष
पति का नाम: रमेश यादव
मोबाइल: ९८७६५ ४३२१०
पता: गांव रामपुर, जिला बाराबंकी, उत्तर प्रदेश
Sunita Devi ko BP 160/100, Tab Amlodipine 5 mg OD shuru.
दिनांक 5 जनवरी 2024`,
  },
  {
    key: "unlabelled",
    label: "Unlabelled narrative",
    text: `Tsering Lepcha, a 36-year-old from Gangtok, presented on 7 April 2024 with high-grade fever.
Known case of Down syndrome screening negative. Her husband Dorjee Lepcha can be reached on +91-97001-22334.
Lepcha, T. was started on IV ceftriaxone; lab accession 482913775201 sent.
Referred by Dr. Meenakshi Sundaram. Insurance PM-JAY ID PMJ77120934.`,
  },
];
