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

import type { JsonValue, ModelParam, ParamType, StepParam } from '~/types'

// Custom parameters of a model: named, typed values sent as they are to its provider.
// A step may give one another value, add one, or not send one; a batch may vary one.
// Any name can be typed: one the provider does not take fails the runs, which say why.
// The backend checks the same rules (core/model_params.py): this side says what is wrong while typing.

export const PARAM_TYPES: { value: ParamType, label: string }[] = [
  { value: 'string', label: 'String' },
  { value: 'integer', label: 'Integer' },
  { value: 'number', label: 'Number' },
  { value: 'boolean', label: 'Boolean' },
  { value: 'json', label: 'JSON' },
]

/** Names the app sets itself, or that would change where a request goes or who pays for it */
export const RESERVED_PARAM_NAMES: ReadonlySet<string> = new Set([
  'model',
  'messages',
  'stream',
  'temperature',
  'response_format',
  'api_key',
  'api_base',
  'base_url',
  'api_version',
  'custom_llm_provider',
  'organization',
  'extra_headers',
  'headers',
  'mock_response',
  'num_retries',
  'timeout',
  'callbacks',
  'allowed_openai_params',
  'drop_params',
])

// --- Values: typed in as text, checked against their type ---

/** The type a value has on its own (how a batch's values, given without one, are sent) */
export function paramTypeOf(value: JsonValue): ParamType {
  if (typeof value === 'boolean')
    return 'boolean'
  if (typeof value === 'number') {
    return Number.isInteger(value)
      ? 'integer'
      : 'number'
  }
  if (typeof value === 'string')
    return 'string'
  return 'json'
}

/** A value as it is typed in: a string as it is, anything else as JSON */
export function paramText(value: JsonValue): string {
  return typeof value === 'string'
    ? value
    : JSON.stringify(value)
}

export type Parsed = { ok: true, value: JsonValue } | { ok: false, error: string }

/** The value a text stands for, as a parameter of a type */
export function parseParamText(type: ParamType, text: string): Parsed {
  const trimmed = text.trim()
  switch (type) {
    case 'string':
      return text === ''
        ? { ok: false, error: 'Enter a value' }
        : { ok: true, value: text }
    case 'integer':
      return /^-?\d+$/.test(trimmed)
        ? {
            ok: true,
            value: Number(trimmed),
          }
        : { ok: false, error: 'A whole number' }
    case 'number': {
      const value = Number(trimmed)
      return trimmed !== '' && Number.isFinite(value)
        ? { ok: true, value }
        : { ok: false, error: 'A number' }
    }
    case 'boolean':
      return trimmed === 'true' || trimmed === 'false'
        ? { ok: true, value: trimmed === 'true' }
        : { ok: false, error: 'true or false' }
    case 'json':
      try {
        return {
          ok: true,
          value: JSON.parse(trimmed) as JsonValue,
        }
      }
      catch {
        return { ok: false, error: 'Not valid JSON' }
      }
  }
}

/**
 * A value typed for a batch, where no type is set: JSON when it reads as JSON (4096, true, {"type": "adaptive"}),
 * else the text as a string (high)
 */
export function inferParamValue(text: string): JsonValue {
  const trimmed = text.trim()
  try {
    return JSON.parse(trimmed) as JsonValue
  }
  catch {
    return trimmed
  }
}

/** Two values are the same parameter value: 1 and 1.0 are, 1 and true are not */
export function sameParamValue(a: JsonValue, b: JsonValue): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

// --- Rows as edited: kept as text until they are valid ---

export interface ParamDraft {
  /** Stays the same while the row is edited, for v-for */
  key: number
  name: string
  type: ParamType
  text: string
}

let lastKey = 0

export function newParamDraft(fields: Partial<Omit<ParamDraft, 'key'>> = {}): ParamDraft {
  lastKey += 1
  return {
    key: lastKey,
    name: '',
    type: 'string',
    text: '',
    ...fields,
  }
}

export function paramDrafts(params: readonly ModelParam[]): ParamDraft[] {
  return params.map(p => newParamDraft({
    name: p.name,
    type: p.type,
    text: paramText(p.value),
  }))
}

/** What is wrong with a parameter's name, among the names already taken */
export function paramNameError(name: string, others: readonly string[]): string | null {
  const trimmed = name.trim()
  if (trimmed === '')
    return 'Enter a name'
  if (RESERVED_PARAM_NAMES.has(trimmed)) {
    return trimmed === 'temperature'
      ? 'Set in the temperature settings'
      : 'Set by the app, not as a parameter'
  }
  if (others.includes(trimmed))
    return 'Already set above'
  return null
}

export interface DraftErrors {
  name: string | null
  value: string | null
}

/** A row left empty is no parameter: it is dropped rather than wrong */
export function isBlankDraft(draft: ParamDraft): boolean {
  return draft.name.trim() === '' && draft.text.trim() === ''
}

/** What is wrong with each row, in order; `taken` are names set elsewhere (a step's model's) */
export function paramDraftErrors(drafts: readonly ParamDraft[], taken: readonly string[] = []): DraftErrors[] {
  return drafts.map((draft, index) => {
    if (isBlankDraft(draft))
      return { name: null, value: null }
    const parsed = parseParamText(draft.type, draft.text)
    return {
      name: paramNameError(draft.name, [
        ...taken,
        ...drafts.slice(0, index).map(d => d.name.trim()),
      ]),
      value: parsed.ok ? null : parsed.error,
    }
  })
}

function draftParam(draft: ParamDraft): ModelParam {
  const parsed = parseParamText(draft.type, draft.text) as { ok: true, value: JsonValue }
  return {
    name: draft.name.trim(),
    type: draft.type,
    value: parsed.value,
  }
}

/** The parameters the rows stand for; null while a row is wrong */
export function draftParams(drafts: readonly ParamDraft[], taken: readonly string[] = []): ModelParam[] | null {
  if (paramDraftErrors(drafts, taken).some(e => e.name || e.value))
    return null
  return drafts.filter(draft => !isBlankDraft(draft)).map(draftParam)
}

/** The parameters of the rows that are right, leaving out the others while they are typed */
export function validDraftParams(drafts: readonly ParamDraft[], taken: readonly string[] = []): ModelParam[] {
  const errors = paramDraftErrors(drafts, taken)
  return drafts.filter((draft, index) => !isBlankDraft(draft) && !errors[index]!.name && !errors[index]!.value).map(draftParam)
}

// --- A step's parameters over its model's ---

/** What a step sends: its model's parameters, as the step changes them */
export function resolveParams(modelParams: readonly ModelParam[], stepParams: readonly StepParam[] = []): Record<string, JsonValue> {
  const values: Record<string, JsonValue> = Object.fromEntries(modelParams.map(p => [p.name, p.value]))
  for (const param of stepParams) {
    if (param.sent === false)
      delete values[param.name]
    else
      values[param.name] = param.value
  }
  return values
}

/** A step's parameters once its model changes: not sending a parameter the new model has not means nothing */
export function stepParamsFor(stepParams: readonly StepParam[], modelParams: readonly ModelParam[]): StepParam[] {
  const names = new Set(modelParams.map(p => p.name))
  return stepParams.filter(p => p.sent !== false || names.has(p.name))
}

/** "reasoning_effort=high", a JSON value as JSON */
export function formatParam(name: string, value: JsonValue): string {
  return `${name}=${paramText(value)}`
}
