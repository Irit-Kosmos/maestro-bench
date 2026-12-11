// MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
// Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
// Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published
// by the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.
//
// SPDX-License-Identifier: AGPL-3.0-or-later

import type { JsonObject, JsonValue, OutputFormat } from '~/types'

export type { OutputFormat }

export const OUTPUT_FORMATS: readonly { value: OutputFormat, label: string, hint: string }[] = [
  { value: 'text', label: 'Text', hint: 'Free text. Nothing is asked of the provider.' },
  { value: 'json', label: 'JSON', hint: 'A JSON object, of any shape. A row whose answer is not one fails.' },
  { value: 'schema', label: 'Schema', hint: 'JSON with these fields, enforced by the provider. A row whose answer differs fails.' },
]

// --- Fields: the schema as the builder edits it ---

export const FIELD_TYPES = [
  'string',
  'number',
  'integer',
  'boolean',
  'enum',
  'array',
  'object',
] as const
export type FieldType = (typeof FIELD_TYPES)[number]
export const ITEM_TYPES = [
  'string',
  'number',
  'integer',
  'boolean',
  'object',
] as const
export type ItemType = (typeof ITEM_TYPES)[number]
const SCALARS = new Set<string>([
  'string',
  'number',
  'integer',
  'boolean',
])

/**
 * One property of the schema, in a flat list: a field's own fields follow it one level deeper.
 * An object has fields of its own, and so does a list of objects (those of each item).
 */
export interface SchemaField {
  key: number
  name: string
  type: FieldType
  /** What a list holds */
  items: ItemType
  optional: boolean
  description: string
  /** The values an enum takes, comma separated */
  values: string
  depth: number
}

let nextKey = 0

export function newSchemaField(depth = 0, change: Partial<SchemaField> = {}): SchemaField {
  return {
    key: ++nextKey,
    name: '',
    type: 'string',
    items: 'string',
    optional: false,
    description: '',
    values: '',
    depth,
    ...change,
  }
}

/** Whether a field holds fields of its own */
export function hasFields(field: Pick<SchemaField, 'type' | 'items'>): boolean {
  return field.type === 'object' || (field.type === 'array' && field.items === 'object')
}

/** Where a field's own fields end: the index after its last one */
export function fieldsEnd(fields: readonly SchemaField[], index: number): number {
  const depth = fields[index]!.depth
  let end = index + 1
  while (end < fields.length && fields[end]!.depth > depth)
    end++
  return end
}

export function enumValues(values: string): string[] {
  return [
    ...new Set(values.split(',').map(v => v.trim()).filter(Boolean)),
  ]
}

interface FieldNode { field: SchemaField, children: FieldNode[] }

function tree(fields: readonly SchemaField[]): FieldNode[] {
  const root: FieldNode[] = []
  const stack: { depth: number, children: FieldNode[] }[] = [
    { depth: -1, children: root },
  ]
  for (const field of fields) {
    while (stack.at(-1)!.depth >= field.depth)
      stack.pop()
    const node = { field, children: [] }
    stack.at(-1)!.children.push(node)
    stack.push({ depth: field.depth, children: node.children })
  }
  return root
}

function objectSchema(nodes: readonly FieldNode[]): JsonObject {
  const named = nodes.filter(node => node.field.name.trim())
  const required = named.filter(node => !node.field.optional).map(node => node.field.name.trim())
  return {
    type: 'object',
    properties: Object.fromEntries(named.map(node => [
      node.field.name.trim(),
      propertySchema(node),
    ])),
    ...(required.length > 0
      ? { required }
      : {}),
  }
}

function propertySchema({ field, children }: FieldNode): JsonObject {
  const schema: JsonObject = field.type === 'enum'
    ? {
        type: 'string',
        enum: enumValues(field.values),
      }
    : field.type === 'array'
      ? {
          type: 'array',
          items: field.items === 'object'
            ? objectSchema(children)
            : { type: field.items },
        }
      : field.type === 'object'
        ? objectSchema(children)
        : { type: field.type }
  return field.description.trim()
    ? {
        ...schema,
        description: field.description.trim(),
      }
    : schema
}

/**
 * The JSON Schema the fields describe, as plain JSON Schema: an optional field is one left out of
 * "required". The rules of strict mode are added by the server when it sends it.
 * Fields without a name are left out, with their own fields.
 */
export function fieldsToSchema(fields: readonly SchemaField[]): JsonObject {
  return objectSchema(tree(fields))
}

// --- From a schema back to fields: null when it says more than fields can show ---

const FIELD_KEYS = new Set([
  'type',
  'description',
  'enum',
  'items',
  'properties',
  'required',
  'additionalProperties',
])

function isObject(value: JsonValue | undefined): value is JsonObject {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/** A type, and whether it also takes null (as strict schemas write an optional field) */
function typeOf(schema: JsonObject): { type: string, nullable: boolean } | null {
  const type = schema.type
  if (typeof type === 'string')
    return { type, nullable: false }
  if (Array.isArray(type) && type.length === 2 && type.includes('null')) {
    const other = type.find(t => t !== 'null')
    return typeof other === 'string'
      ? { type: other, nullable: true }
      : null
  }
  return null
}

function objectFields(schema: JsonObject, depth: number): SchemaField[] | null {
  if (Object.keys(schema).some(key => !FIELD_KEYS.has(key)))
    return null
  if (schema.additionalProperties !== undefined && schema.additionalProperties !== false)
    return null
  const properties = schema.properties ?? {}
  if (!isObject(properties))
    return null
  const required = new Set(Array.isArray(schema.required)
    ? schema.required
    : [])
  const fields: SchemaField[] = []
  for (const [name, property] of Object.entries(properties)) {
    const own = isObject(property)
      ? propertyFields(name, property, !required.has(name), depth)
      : null
    if (!own)
      return null
    fields.push(...own)
  }
  return fields
}

function propertyFields(name: string, schema: JsonObject, optional: boolean, depth: number): SchemaField[] | null {
  const kind = typeOf(schema)
  if (!kind || Object.keys(schema).some(key => !FIELD_KEYS.has(key)))
    return null
  const description = typeof schema.description === 'string'
    ? schema.description
    : ''
  const base = { name, optional: optional || kind.nullable, description }
  if (schema.enum !== undefined) {
    const values = Array.isArray(schema.enum)
      ? schema.enum.filter(v => v !== null)
      : null
    if (kind.type !== 'string' || !values?.every(v => typeof v === 'string' && !v.includes(',')))
      return null
    return [
      newSchemaField(depth, {
        ...base,
        type: 'enum',
        values: values.join(', '),
      }),
    ]
  }
  if (SCALARS.has(kind.type)) {
    return [
      newSchemaField(depth, { ...base, type: kind.type as FieldType }),
    ]
  }
  if (kind.type === 'object') {
    const children = objectFields(schema, depth + 1)
    return children && [
      newSchemaField(depth, { ...base, type: 'object' }),
      ...children,
    ]
  }
  if (kind.type === 'array' && isObject(schema.items)) {
    const item = typeOf(schema.items)
    if (item?.type === 'object' && !item.nullable) {
      const children = objectFields(schema.items, depth + 1)
      return children && [
        newSchemaField(depth, { ...base, type: 'array', items: 'object' }),
        ...children,
      ]
    }
    if (item && !item.nullable && SCALARS.has(item.type) && Object.keys(schema.items).every(key => key === 'type')) {
      return [
        newSchemaField(depth, { ...base, type: 'array', items: item.type as ItemType }),
      ]
    }
  }
  return null
}

/** The fields of a schema, or null when it uses what fields cannot show (it is then edited as JSON) */
export function schemaToFields(schema: JsonValue): SchemaField[] | null {
  if (!isObject(schema) || schema.type !== 'object')
    return null
  return objectFields(schema, 0)
}

// --- From an example of an answer ---

function itemType(values: readonly JsonValue[]): ItemType {
  const value = values.find(v => v !== null)
  if (isObject(value))
    return 'object'
  if (typeof value === 'number') {
    return values.every(v => typeof v !== 'number' || Number.isInteger(v))
      ? 'integer'
      : 'number'
  }
  return typeof value === 'boolean'
    ? 'boolean'
    : 'string'
}

/** One object with every key the objects of a list have, for the fields of its items */
function mergedObject(values: readonly JsonValue[]): JsonObject {
  const merged: JsonObject = {}
  for (const value of values.filter(isObject)) {
    for (const [key, v] of Object.entries(value)) {
      merged[key] ??= v
    }
  }
  return merged
}

function exampleFields(value: JsonObject, depth: number): SchemaField[] {
  return Object.entries(value).flatMap(([name, v]) => {
    if (isObject(v)) {
      return [
        newSchemaField(depth, { name, type: 'object' }),
        ...exampleFields(v, depth + 1),
      ]
    }
    if (Array.isArray(v)) {
      const items = itemType(v)
      const field = newSchemaField(depth, { name, type: 'array', items })
      return items === 'object'
        ? [
            field,
            ...exampleFields(mergedObject(v), depth + 1),
          ]
        : [field]
    }
    if (typeof v === 'number') {
      return [
        newSchemaField(depth, {
          name,
          type: Number.isInteger(v)
            ? 'integer'
            : 'number',
        }),
      ]
    }
    if (typeof v === 'boolean') {
      return [
        newSchemaField(depth, { name, type: 'boolean' }),
      ]
    }
    // Null says nothing of the type: text, that may be left empty
    return [
      newSchemaField(depth, { name, optional: v === null }),
    ]
  })
}

/** The fields of an answer like this one; null when it is not a JSON object */
export function exampleToFields(text: string): SchemaField[] | null {
  try {
    const value = JSON.parse(text) as JsonValue
    return isObject(value)
      ? exampleFields(value, 0)
      : null
  }
  catch {
    return null
  }
}

// --- Checks ---

export interface FieldErrors { name?: string, values?: string }

/** What keeps each field from being saved; a field without a name is left out, not an error */
export function schemaFieldErrors(fields: readonly SchemaField[]): FieldErrors[] {
  const errors: FieldErrors[] = fields.map(() => ({}))
  const siblings = new Map<string, number>()
  const parents: number[] = []
  fields.forEach((field, index) => {
    parents.length = field.depth
    const name = field.name.trim()
    if (!name)
      return
    const sibling = `${parents.join('/')}:${name}`
    if (siblings.has(sibling))
      errors[index]!.name = 'Already a field here'
    else if (name.includes('.'))
      errors[index]!.name = 'A dot would split its path'
    siblings.set(sibling, index)
    if (field.type === 'enum' && enumValues(field.values).length === 0)
      errors[index]!.values = 'List the values, separated by commas'
    parents[field.depth] = field.key
  })
  return errors
}

/** Why a schema written as JSON cannot be saved, or null when it can */
export function outputSchemaIssue(text: string): string | null {
  if (!text.trim())
    return 'Describe the answer: add a field'
  let schema: JsonValue
  try {
    schema = JSON.parse(text) as JsonValue
  }
  catch {
    return 'Not valid JSON'
  }
  if (!isObject(schema))
    return 'The schema must be a JSON object'
  if (schema.type !== 'object')
    return 'The schema must describe an object ("type": "object")'
  if (isObject(schema.properties) && Object.keys(schema.properties).length === 0)
    return 'Describe the answer: add a field'
  return null
}

export function formatSchema(schema: JsonValue): string {
  return JSON.stringify(schema, null, 2)
}

// --- Reading a schema ---

/** The paths of an answer, as mappings read them: single values, and lists (see useAgentOutputPaths) */
export function schemaPaths(schema: JsonValue | null | undefined): { paths: string[], list_paths: string[] } {
  const paths: string[] = []
  const lists: string[] = []
  function walk(node: JsonValue | undefined, prefix: string) {
    if (!isObject(node) || !isObject(node.properties))
      return
    for (const [name, property] of Object.entries(node.properties)) {
      const path = prefix
        ? `${prefix}.${name}`
        : name
      const kind = isObject(property)
        ? typeOf(property)?.type
        : undefined
      if (kind === 'object' || (isObject(property) && isObject(property.properties)))
        walk(property, path)
      else if (kind === 'array')
        lists.push(path)
      else
        paths.push(path)
    }
  }
  walk(schema ?? undefined, '')
  return { paths, list_paths: lists }
}

/** How a field's type reads: "list of integer", "enum: A1, B2" */
export function fieldTypeLabel(field: SchemaField): string {
  if (field.type === 'array') {
    return field.items === 'object'
      ? 'list of objects'
      : `list of ${field.items}`
  }
  return field.type
}
