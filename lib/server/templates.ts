import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import type { TemplateCategory, TemplateMeta } from "@/lib/types";

const TEMPLATES_DIR = path.join(process.cwd(), "templates");
const MANIFEST_PATH = path.join(TEMPLATES_DIR, "manifest.json");

interface Manifest {
  templates: TemplateMeta[];
}

function loadManifest(): TemplateMeta[] {
  const raw = JSON.parse(readFileSync(MANIFEST_PATH, "utf8")) as Manifest;
  return raw.templates
    .map((template) => ({
      ...template,
      file: path.join(template.category, template.file),
    }))
    .filter((template) =>
      existsSync(path.join(TEMPLATES_DIR, template.file)),
    );
}

export function getTemplates(category?: TemplateCategory): TemplateMeta[] {
  const all = loadManifest();
  return category ? all.filter((t) => t.category === category) : all;
}

export function getTemplate(id: string): TemplateMeta {
  const template = loadManifest().find((t) => t.id === id);
  if (!template) {
    throw new Error(`Unknown template: ${id}`);
  }
  return template;
}