export type TemplateCategory = "cv" | "cl";

export interface TemplateMeta {
  id: string;
  file: string;
  category: TemplateCategory;
  name: string;
}

export interface ExperienceEntry {
  title: string;
  company?: string;
  location?: string;
  startDate: string;
  endDate?: string;
  scope?: string;
  bullets: string[];
}

export interface EducationEntry {
  degree: string;
  institution?: string;
  year?: string;
  endYear?: string;
  details?: string;
}

export interface Certification {
  name: string;
  year?: string;
}

export interface Language {
  language: string;
  level?: string;
}

export interface SkillCategory {
  name: string;
  examples: string[];
}

export interface CvData {
  fullName: string;
  targetTitle?: string;
  address?: string;
  city?: string;
  postcode?: string;
  country?: string;
  phone?: string;
  email?: string;
  linkedin?: string;
  summary: string;
  skills: string[];
  competencies?: string[];
  certifications?: Certification[];
  languages?: Language[];
  skillCategories?: SkillCategory[];
  experience: ExperienceEntry[];
  education: EducationEntry[];
}

export type CoverLetterBlock =
  | { paragraph: string }
  | { bullets: { intro?: string; items: string[] } };

export interface CoverLetterData {
  fullName: string;
  address?: string;
  city?: string;
  postcode?: string;
  country?: string;
  phone?: string;
  email?: string;
  department?: string;
  extension?: string;
  workEmail?: string;
  institution?: string;
  position?: string;
  date?: string;
  recipientName?: string;
  recipientTitle?: string;
  company?: string;
  companyAddress?: string;
  companyCity?: string;
  companyPostcode?: string;
  recipientDepartment?: string;
  referenceNumber?: string;
  jobTitle?: string;
  postNominals?: string;
  introParagraph?: string;
  researchParagraph?: string;
  teachingParagraph?: string;
  fitParagraph?: string;
  closingParagraph?: string;
  blocks: CoverLetterBlock[];
}

export interface DocumentRecord {
  id: string;
  kind: TemplateCategory;
  name: string;
  data: CvData | CoverLetterData;
  createdAt: string;
  updatedAt: string;
}

export type DocumentInput = {
  kind: TemplateCategory;
  name: string;
  data: CvData | CoverLetterData;
};

export type DocumentFormat = "html" | "pdf" | "docx";

export interface FileRecord {
  id: string;
  filename: string;
  contentType: string;
  size: number;
  createdAt: string;
}