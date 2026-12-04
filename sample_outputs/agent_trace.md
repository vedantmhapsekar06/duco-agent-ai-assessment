# Agent trace

Final status: **COMPLETED** | planner: `rules`

| # | Phase | Tool | Outcome | Critic / error notes |
|---|---|---|---|---|
| 1 | INTAKE | `understand_query` | accepted |  |
| 2 | INTAKE | `extract_mri` | accepted |  |
| 3 | INTAKE | `extract_invoice` | accepted |  |
| 4 | INTAKE | `extract_estimate` | accepted |  |
| 5 | CODING | `code_services` | accepted |  |
| 6 | CODING | `verify_clinical` | accepted |  |
| 7 | COVERAGE | `fetch_coverage` | accepted |  |
| 8 | COVERAGE | `determine_cob` | accepted |  |
| 9 | AUTHORIZATION | `check_preauth` | accepted |  |
| 10 | ADJUDICATION | `adjudicate` | accepted |  |
| 11 | AUTHORIZATION | `draft_preauth` | accepted |  |
| 12 | AUTHORIZATION | `submit_preauth` | rejected -> redo draft_preauth | Insurer2 asks for: acl_imaging_evidence, medical_necessity, meniscus_imaging_evidence, cob_declaration; Insurer1 asks for: acl_imaging_evidence, medical_necessity, meniscus_imaging_evidence, cob_declaration, primary_insurer_details, expected_primary_payment |
| 13 | AUTHORIZATION | `draft_preauth` | accepted |  |
| 14 | AUTHORIZATION | `submit_preauth` | accepted |  |
| 15 | DELIVERY | `write_letters` | accepted |  |
| 16 | DELIVERY | `write_pt_cover` | accepted |  |
| 17 | DELIVERY | `write_breakdown` | accepted |  |
| 18 | DELIVERY | `render_cost_flow` | accepted |  |
| 19 | DELIVERY | `brief_audio` | accepted |  |
