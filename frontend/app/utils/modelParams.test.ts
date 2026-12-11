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

import { describe, expect, it } from 'vitest'
import { draftParams, inferParamValue, newParamDraft, paramDraftErrors, paramDrafts, paramTypeOf, parseParamText, resolveParams, sameParamValue, stepParamsFor } from './modelParams'

describe('parseParamText', () => {
  it.each([
    ['string', 'high', 'high'],
    ['integer', ' 4096 ', 4096],
    ['number', '0.5', 0.5],
    ['boolean', 'false', false],
    [
      'json',
      '{"type": "adaptive"}',
      { type: 'adaptive' },
    ],
    [
      'json',
      '["\\n\\n", "END"]',
      ['\n\n', 'END'],
    ],
  ] as const)('reads a %s', (type, text, value) => {
    expect(parseParamText(type, text)).toEqual({ ok: true, value })
  })

  it.each([
    ['string', ''],
    ['integer', '1.5'],
    ['integer', 'many'],
    ['number', ''],
    ['boolean', 'yes'],
    ['json', '{type: adaptive}'],
  ] as const)('refuses a %s it cannot read: %j', (type, text) => {
    expect(parseParamText(type, text).ok).toBe(false)
  })
})

describe('inferParamValue', () => {
  it('reads JSON, else keeps the text', () => {
    expect([
      ' 4096',
      'true',
      '{"effort":"low"}',
      'high',
      '"quoted"',
    ].map(inferParamValue))
      .toEqual([
        4096,
        true,
        { effort: 'low' },
        'high',
        'quoted',
      ])
  })

  it('gives each value its own type', () => {
    expect([
      1,
      1.5,
      true,
      'x',
      { a: 1 },
      null,
    ].map(paramTypeOf))
      .toEqual([
        'integer',
        'number',
        'boolean',
        'string',
        'json',
        'json',
      ])
  })

  it('tells true from 1', () => {
    expect(sameParamValue(1, true)).toBe(false)
    expect(sameParamValue({
      a: [1],
    }, {
      a: [1],
    })).toBe(true)
  })
})

describe('drafts', () => {
  it('turn back into the parameters they come from', () => {
    const params = [
      { name: 'reasoning_effort', type: 'string' as const, value: 'high' },
      {
        name: 'thinking',
        type: 'json' as const,
        value: { type: 'adaptive' },
      },
      { name: 'logprobs', type: 'boolean' as const, value: true },
    ]
    expect(draftParams(paramDrafts(params))).toEqual(params)
  })

  it('say what is wrong with each row', () => {
    const drafts = [
      newParamDraft({ name: 'top_k', type: 'integer', text: '5' }),
      newParamDraft({ name: 'top_k', type: 'integer', text: 'five' }),
      newParamDraft({ name: 'api_key', text: 'sk' }),
      newParamDraft({ name: '', text: 'x' }),
      newParamDraft({ name: 'temperature', type: 'number', text: '0' }),
    ]
    expect(paramDraftErrors(drafts)).toEqual([
      { name: null, value: null },
      { name: 'Already set above', value: 'A whole number' },
      { name: 'Set by the app, not as a parameter', value: null },
      { name: 'Enter a name', value: null },
      { name: 'Set in the temperature settings', value: null },
    ])
    expect(draftParams(drafts)).toBeNull()
  })

  it('drop a row left empty', () => {
    const drafts = [
      newParamDraft({ name: 'seed', type: 'integer', text: '7' }),
      newParamDraft(),
    ]
    expect(paramDraftErrors(drafts)[1]).toEqual({ name: null, value: null })
    expect(draftParams(drafts)).toEqual([
      { name: 'seed', type: 'integer', value: 7 },
    ])
  })

  it('have keys of their own', () => {
    expect(newParamDraft().key).not.toBe(newParamDraft().key)
  })
})

describe('a step over its model', () => {
  const model = [
    { name: 'reasoning_effort', type: 'string' as const, value: 'low' },
    { name: 'max_tokens', type: 'integer' as const, value: 900 },
  ]

  it('changes, adds and leaves out parameters', () => {
    expect(resolveParams(model, [
      { name: 'reasoning_effort', type: 'string', value: 'high' },
      { name: 'top_k', type: 'integer', value: 4 },
      {
        name: 'max_tokens',
        type: 'json',
        value: null,
        sent: false,
      },
    ])).toEqual({ reasoning_effort: 'high', top_k: 4 })
  })

  it('keeps its values on another model, and leaves out only what that model has', () => {
    const step = [
      { name: 'reasoning_effort', type: 'string' as const, value: 'high' },
      {
        name: 'max_tokens',
        type: 'json' as const,
        value: null,
        sent: false,
      },
      {
        name: 'seed',
        type: 'json' as const,
        value: null,
        sent: false,
      },
    ]
    expect(stepParamsFor(step, model).map(p => p.name)).toEqual(['reasoning_effort', 'max_tokens'])
  })
})
