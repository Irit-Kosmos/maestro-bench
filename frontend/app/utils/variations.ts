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

import type { AgentConfiguration, AgentInputMapping, DatasetAxisDraft, Experiment, FieldVariationDraft, JsonValue, Model, PromptVersion, Variation, VariationDraft, VariationField } from '~/types'
import { resolveParams, sameParamValue } from './modelParams'
import { mappingSource } from './steps'
import { isMappingComplete, parsePromptVariables } from './utils'

// Past this many experiments at once, ask before starting (each one is a paid run over the whole sample)
export const BATCH_CONFIRM_THRESHOLD = 10

export const VARIATION_FIELDS: { value: VariationField, label: string, icon: string }[] = [
  { value: 'model_id', label: 'Model', icon: 'i-ph-cpu-bold' },
  { value: 'prompt_version_id', label: 'Prompt version', icon: 'i-ph-chat-text-bold' },
  { value: 'temperature', label: 'Temperature', icon: 'i-ph-thermometer-bold' },
  { value: 'param', label: 'Parameter', icon: 'i-ph-sliders-horizontal-bold' },
]

/** Value of a varied field in the base configuration (a temperature left empty is the model's default: null) */
export function baseValue(config: AgentConfiguration | undefined, field: FieldVariationDraft['field']): number | null {
  if (field === 'temperature')
    return config?.temperature ?? null
  return (field === 'model_id'
    ? config?.model_id
    : config?.prompt_version_id) ?? null
}

/** What the base configuration sends for a parameter: the step's value, else its model's; undefined when it sends none */
export function baseParamValue(
  config: AgentConfiguration | undefined,
  models: readonly Model[],
  param: string,
): JsonValue | undefined {
  const model = models.find(m => m.id === config?.model_id)
  return resolveParams(model?.params ?? [], config?.params)[param]
}

/** The values that run on one axis: the base configuration's, then what the variation adds */
export function resolveVariations(
  drafts: readonly VariationDraft[],
  configs: Record<string, AgentConfiguration>,
  models: readonly Model[] = [],
): Variation[] {
  return drafts.map((draft) => {
    if (draft.field === 'param') {
      const base = baseParamValue(configs[draft.step_key], models, draft.param)
      const added = draft.extras.filter(value => base === undefined || !sameParamValue(value, base))
      // A parameter the setup does not send has no base value to run
      return {
        step_key: draft.step_key,
        field: 'param',
        param: draft.param,
        values: base === undefined
          ? added
          : [base, ...added],
      }
    }
    const base = baseValue(configs[draft.step_key], draft.field)
    const added = draft.extras.filter(value => value !== base)
    // A model or prompt not chosen yet has no base value to run
    return {
      step_key: draft.step_key,
      field: draft.field,
      values: base === null && draft.field !== 'temperature'
        ? added
        : [base, ...added],
    }
  })
}

/** An empty axis on a field of a step */
export function newVariationDraft(stepKey: string, field: VariationField): VariationDraft {
  return field === 'param'
    ? {
        step_key: stepKey,
        field,
        param: '',
        extras: [],
      }
    : { step_key: stepKey, field, extras: [] }
}

/** Experiments the grid generates: one per combination of values, minus the base one when it already exists */
export function variationCount(variations: readonly Variation[], skipBase = false): number {
  if (variations.length === 0)
    return 0
  const total = variations.reduce((product, v) => product * v.values.length, 1)
  return Math.max(total - (skipBase ? 1 : 0), 0)
}

/**
 * Variables that the prompt versions of a variation have and the step's current prompt does not.
 * They share the step's mappings, so each one needs a source of its own.
 */
export function addedVariables(
  draft: VariationDraft,
  config: AgentConfiguration | undefined,
  promptVersions: readonly PromptVersion[],
): string[] {
  if (draft.field !== 'prompt_version_id')
    return []
  const variablesOf = (id: number | undefined) => parsePromptVariables(promptVersions.find(v => v.id === id)?.variables)
  const own = new Set(variablesOf(config?.prompt_version_id))
  return [
    ...new Set(draft.extras.flatMap(variablesOf).filter(variable => !own.has(variable))),
  ]
}

/** The same, per step (by step key) */
export function addedVariablesByStep(
  drafts: readonly VariationDraft[],
  configs: Record<string, AgentConfiguration>,
  promptVersions: readonly PromptVersion[],
): Record<string, string[]> {
  const byStep: Record<string, string[]> = {}
  for (const draft of drafts) {
    const added = addedVariables(draft, configs[draft.step_key], promptVersions)
    if (added.length > 0) {
      byStep[draft.step_key] = [
        ...new Set([
          ...(byStep[draft.step_key] ?? []),
          ...added,
        ]),
      ]
    }
  }
  return byStep
}

/** How many of those variables still have no complete mapping */
export function unmappedAddedCount(added: Record<string, readonly string[]>, configs: Record<string, AgentConfiguration>): number {
  return Object.entries(added).reduce((total, [stepKey, variables]) => {
    const mapped = new Set((configs[stepKey]?.input_mappings ?? []).filter(isMappingComplete).map(m => m.variable))
    return total + variables.filter(variable => !mapped.has(variable)).length
  }, 0)
}

/** Why the variations cannot be submitted yet, in words */
export function variationIssues(drafts: readonly VariationDraft[]): string[] {
  const seen = new Set<string>()
  const issues = new Set<string>()
  for (const draft of drafts) {
    if (draft.field === 'param' && draft.param.trim() === '')
      issues.add('Choose the parameter each parameter variation changes')
    const key = draft.field === 'param'
      ? `${draft.step_key}:param:${draft.param}`
      : `${draft.step_key}:${draft.field}`
    if (seen.has(key))
      issues.add('Two variations change the same field of the same step')
    seen.add(key)
  }
  return [...issues]
}

// --- The dataset axis: the same setup on other datasets, their columns standing for the base one's ---

/**
 * Columns of the base dataset the pipeline reads: those its mappings name, and for a step without
 * mappings (it gets the whole row) the variables of its prompts that are columns.
 */
export function usedColumns(
  configs: Record<string, AgentConfiguration>,
  drafts: readonly VariationDraft[],
  promptVersions: readonly PromptVersion[],
  baseHeaders: readonly string[],
): string[] {
  const headers = new Set(baseHeaders)
  const used = new Set<string>()
  for (const [stepKey, config] of Object.entries(configs)) {
    if (!config || config.is_active === false)
      continue
    const mappings = config.input_mappings ?? []
    for (const mapping of mappings) {
      if (mapping.source === 'dataset' && mapping.sourceColumn)
        used.add(mapping.sourceColumn)
    }
    if (mappings.length > 0)
      continue
    const versionIds = [
      config.prompt_version_id,
      ...drafts.flatMap(d => d.step_key === stepKey && d.field === 'prompt_version_id'
        ? d.extras
        : []),
    ]
    for (const id of versionIds) {
      for (const variable of parsePromptVariables(promptVersions.find(v => v.id === id)?.variables)) {
        if (headers.has(variable))
          used.add(variable)
      }
    }
  }
  return [...used]
}

/** The column of a dataset that stands for a base column by default: the one of the same name, whatever its case */
export function matchingColumn(base: string, headers: readonly string[]): string | undefined {
  return headers.find(h => h === base) ?? headers.find(h => h.toLowerCase() === base.toLowerCase())
}

/** The column that stands for a base column: the one picked, else the matching one; undefined for none */
export function columnFor(base: string, headers: readonly string[], picks: Record<string, string> | undefined): string | undefined {
  if (picks && base in picks)
    return picks[base] || undefined
  return matchingColumn(base, headers)
}

/** Every base column with a column standing for it ({ base: column }) */
export function columnMap(baseHeaders: readonly string[], headers: readonly string[], picks: Record<string, string> | undefined): Record<string, string> {
  const map: Record<string, string> = {}
  for (const base of baseHeaders) {
    const column = columnFor(base, headers, picks)
    if (column)
      map[base] = column
  }
  return map
}

/** Columns the pipeline reads that nothing stands for in a dataset */
export function missingColumns(used: readonly string[], headers: readonly string[], picks: Record<string, string> | undefined): string[] {
  return used.filter(base => !columnFor(base, headers, picks))
}

/** Columns of a dataset that give way to another of its columns taking their name */
export function shadowedColumns(map: Record<string, string>, headers: readonly string[]): string[] {
  return Object.entries(map).filter(([base, column]) => column !== base && headers.includes(base)).map(([base]) => base)
}

/** The dataset axis as submitted: the base dataset first, then the added ones with their columns */
export function datasetVariation(
  baseId: number,
  draft: DatasetAxisDraft,
  baseHeaders: readonly string[],
  headersOf: (id: number) => readonly string[] | undefined,
): Variation {
  const extras = draft.extras.filter(id => id !== baseId)
  return {
    step_key: 'dataset',
    field: 'dataset_id',
    values: [baseId, ...extras],
    column_maps: Object.fromEntries(extras.map(id => [
      id,
      columnMap(baseHeaders, headersOf(id) ?? [], draft.picks[id]),
    ])),
  }
}

// --- Is the form still the experiment it was copied from? ---

interface Signature {
  dataset_id: number | null | undefined
  sampling: (number | string | null)[]
  agents: unknown[]
  columns: [string, string][]
}

function mappingSignature(mappings: readonly { variable: string, source: string, sourceColumn?: string, sourceStep?: string, sourceAgentId?: number, sourceOutput?: string, sourcePath?: string, staticValue?: string }[] | null | undefined) {
  return [
    ...(mappings ?? []),
  ]
    .sort((a, b) => a.variable.localeCompare(b.variable))
    .map(m => [
      m.variable,
      m.source,
      m.sourceColumn ?? '',
      mappingSource(m as AgentInputMapping) ?? null,
      m.sourceOutput ?? '',
      m.sourcePath ?? '',
      m.staticValue ?? '',
    ])
}

function agentsSignature(steps: { step_key: string, config: AgentConfiguration }[]) {
  return [...steps]
    .sort((a, b) => (a.config.execution_order ?? 0) - (b.config.execution_order ?? 0) || a.step_key.localeCompare(b.step_key, undefined, { numeric: true }))
    .map(({ step_key, config }) => [
      step_key,
      config.prompt_version_id ?? null,
      config.model_id ?? null,
      config.temperature ?? null,
      config.max_tokens ?? null,
      // The order the parameters were set in says nothing
      [
        ...(config.params ?? []),
      ]
        .sort((a, b) => a.name.localeCompare(b.name))
        .map(p => p.sent === false
          ? [p.name, false]
          : [p.name, true, p.value]),
      mappingSignature(config.input_mappings),
      (config.formulas ?? []).map(f => [f.name, f.formula]),
    ])
}

/** What an experiment runs, comparable between the form and the experiment it was copied from */
export function formSignature(
  datasetId: number | null | undefined,
  sampling: { sampling_type?: string, sampling_size?: number, sampling_start_row?: number, sampling_end_row?: number, sampling_seed?: number },
  configurations: Record<string, AgentConfiguration>,
  columnMap?: Record<string, string> | null,
): string {
  const signature: Signature = {
    dataset_id: datasetId,
    // A random sample is the same rows only with the same seed
    sampling: [
      sampling.sampling_type ?? 'all',
      sampling.sampling_size ?? null,
      sampling.sampling_start_row ?? null,
      sampling.sampling_end_row ?? null,
      sampling.sampling_type === 'random'
        ? sampling.sampling_seed ?? null
        : null,
    ],
    agents: agentsSignature(Object.entries(configurations)
      .filter(([, config]) => config?.is_active !== false)
      .map(([key, config]) => ({ step_key: key, config }))),
    // The same dataset read under other column names is other rows
    columns: Object.entries(columnMap ?? {}).sort(([a], [b]) => a.localeCompare(b)),
  }
  return JSON.stringify(signature)
}

export function experimentSignature(experiment: Experiment): string {
  return formSignature(
    experiment.dataset_id,
    {
      sampling_type: experiment.sampling_type ?? undefined,
      sampling_size: experiment.sampling_size ?? undefined,
      sampling_start_row: experiment.sampling_start_row ?? undefined,
      sampling_end_row: experiment.sampling_end_row ?? undefined,
      sampling_seed: experiment.sampling_seed ?? undefined,
    },
    Object.fromEntries((experiment.experiment_configs ?? [])
      .filter(config => config.is_active)
      .map(config => [
        config.step_key,
        {
          prompt_version_id: config.prompt_version_id ?? undefined,
          model_id: config.model_id ?? undefined,
          temperature: config.temperature ?? undefined,
          max_tokens: config.max_tokens ?? undefined,
          params: config.params ?? [],
          execution_order: config.execution_order,
          input_mappings: config.input_mappings ?? [],
          formulas: config.formulas ?? undefined,
        },
      ])),
    experiment.column_map,
  )
}
