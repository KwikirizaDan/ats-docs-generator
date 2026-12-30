import { createDocument, listDocuments } from "../lib/server/db";
import type { CoverLetterData, CvData } from "../lib/types";

const demoCv: CvData = {
  fullName: "Sarah Collins",
  targetTitle: "Senior Frontend Engineer",
  address: "24 Kingsley Road",
  city: "Manchester",
  postcode: "M3 5HT",
  country: "United Kingdom",
  phone: "+44 7700 900345",
  email: "sarah.collins@example.com",
  linkedin: "linkedin.com/in/sarahcollins",
  summary:
    "Frontend engineer with 8 years of experience building accessible, high-performance web applications. Proven record of leading UI platform initiatives and mentoring engineers while shipping reliable, user-centred products for global audiences.",
  skills: ["React", "TypeScript", "Next.js", "Accessibility", "Design Systems", "Testing"],
  competencies: ["Technical Leadership", "Performance Optimisation", "Cross-team Delivery"],
  certifications: [
    { name: "AWS Solutions Architect Associate", year: "2022" },
    { name: "Scrum Master (PSM I)", year: "2021" },
  ],
  languages: [
    { language: "English", level: "Native" },
    { language: "Spanish", level: "Professional" },
  ],
  skillCategories: [
    {
      name: "Frontend Engineering",
      examples: [
        "Built component libraries used by 4 product teams.",
        "Reduced bundle size by 38% through code-splitting and tree-shaking.",
      ],
    },
    {
      name: "Design Systems",
      examples: [
        "Authored 60+ accessible components against WCAG AA.",
        "Introduced visual regression testing across all releases.",
      ],
    },
  ],
  experience: [
    {
      title: "Senior Frontend Engineer",
      company: "Meridian Labs",
      location: "Manchester, UK",
      startDate: "Mar 2022",
      endDate: "Present",
      scope: "Lead frontend engineer for a team of 5 on the customer dashboard platform.",
      bullets: [
        "Migrated a 1.2M-line legacy codebase to TypeScript and Next.js with zero downtime.",
        "Cut core web vitals CLS by 42%, raising Lighthouse scores across key flows.",
        "Championed an accessibility review programme covering 90% of the product surface.",
        "Mentored two mid-level engineers who later joined a senior track.",
      ],
    },
    {
      title: "Frontend Engineer",
      company: "Northwind Studios",
      location: "Leeds, UK",
      startDate: "Jun 2019",
      endDate: "Feb 2022",
      bullets: [
        "Delivered a design-system library adopted by 3 product squads.",
        "Improved test coverage from 40% to 78% using React Testing Library.",
        "Led the migration of a checkout flow to React, lifting conversion by 9%.",
      ],
    },
    {
      title: "Junior Developer",
      company: "Bright Digital",
      location: "Sheffield, UK",
      startDate: "Aug 2016",
      endDate: "May 2019",
      bullets: [
        "Shipped 15+ client sites on a shared component framework.",
        "Introduced automated build pipelines that cut release time by half.",
      ],
    },
  ],
  education: [
    {
      degree: "BSc Computer Science",
      institution: "University of Manchester",
      year: "2012",
      endYear: "2016",
      details: "First-class honours. Dissertation on usability patterns in single-page applications.",
    },
  ],
};

const demoCoverLetter: CoverLetterData = {
  fullName: "Sarah Collins",
  address: "24 Kingsley Road",
  city: "Manchester",
  postcode: "M3 5HT",
  country: "United Kingdom",
  phone: "+44 7700 900345",
  email: "sarah.collins@example.com",
  date: "2026-09-18",
  recipientName: "Amelia Hart",
  recipientTitle: "Head of Engineering",
  company: "Meridian Labs",
  jobTitle: "Senior Frontend Engineer",
  referenceNumber: "ENG-447",
  blocks: [
    {
      paragraph:
        "I am writing to apply for the Senior Frontend Engineer position at Meridian Labs, advertised on LinkedIn. My eight years of experience building accessible, high-performance web applications align closely with the requirements of the role.",
    },
    {
      bullets: {
        intro: "Three achievements I believe are most relevant:",
        items: [
          "Migrated a 1.2M-line legacy codebase to Next.js and TypeScript with no downtime.",
          "Cut core web vitals CLS by 42% and raised Lighthouse scores across key user flows.",
          "Championed an accessibility review programme covering 90% of the product surface.",
        ],
      },
    },
    {
      paragraph:
        "Beyond delivery, I care deeply about the craft of engineering. I have mentored engineers, authored component libraries in line with WCAG AA, and introduced testing practices that give teams confidence to ship quickly.",
    },
    {
      paragraph:
        "I would welcome the opportunity to discuss how I can contribute to Meridian Labs and the people using its products. Thank you for your time and consideration.",
    },
  ],
};

async function seed(): Promise<void> {
  const existing = await listDocuments("any");
  const byName = new Map(existing.map((doc) => [doc.name, doc]));

  const seeds: { kind: "cv" | "cl"; name: string; data: CvData | CoverLetterData }[] = [
    { kind: "cv", name: "Demo - Sarah Collins CV", data: demoCv },
    { kind: "cl", name: "Demo - Cover Letter (Senior Frontend Engineer)", data: demoCoverLetter },
  ];

  for (const seed of seeds) {
    if (byName.has(seed.name)) {
      console.log(`skip  ${seed.name} (already exists)`);
      continue;
    }
    const record = await createDocument({
      kind: seed.kind,
      name: seed.name,
      data: seed.data,
    });
    console.log(`seed  ${record.kind}  ${record.name}  (${record.id})`);
  }
}

seed().catch((error) => {
  console.error("Seeding failed:", error);
  process.exitCode = 1;
});