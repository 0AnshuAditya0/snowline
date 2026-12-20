# Snowline

**Winter grid crew re-dispatch optimizer. When a snowstorm knocks out power across a hill district, every re-plan strands a crew on a blocked road. Snowline re-plans the least.**

Built for the AWS First Commit hackathon (winter theme).

## The person and the moment
Ritu coordinates field crews for a power discom in a Himachal hill district. It is 8 PM in January, snow has fallen since afternoon, outages keep arriving, roads are closing, and crews are already mid-route. Today that is a whiteboard, phone calls and gut feel, and every manual reassignment ripples: each change is a truck turning around on an icy road.

## What it does
- Keeps a living dispatch plan: crews (skill, shift hours left), sites (priority: medical > residential > commercial), a road network with snow-blocked edges.
- Ingests outages and road closures while crews are mid-route and re-solves with **OR-Tools CP-SAT**, with **moved crews as a first-class objective**.
- **Frozen region:** only crews near the disruption are freed. Everyone else is hard-fixed to the previous plan, so they provably cannot move.
- **Infeasibility ladder:** if the freed neighborhood can't cover a site (e.g. no substation technician nearby), widen the radius 30 → 60 → 120 min → everyone, logging every rung.
- **Immutable plan versions:** every solve writes version N+1 and never overwrites N (DynamoDB conditional write). The UI shows who moved, who stayed, and why.
- Every plan is checked by an **independent verifier** that re-derives all constraints (skill, reachability, shift budget, coverage) from raw data.

## Result
Same 10-event storm (outages + snow-blocked roads) on a loaded district (15 crews, 42 sites), two strategies:

| | total crews moved | max per event |
|---|---|---|
| Snowline (frozen region + ladder) | **12** | 3 |
| Naive (memoryless from-scratch re-solve) | **48** | 7 |

About 4x fewer moves, with 0 constraint violations across all plans. Reproduce with `python -m sim.storm --heavy 30` (the saved run is in `demo_plans/storm_report.json`). The naive figure varies by 1 or 2 between runs because the solver breaks ties differently. Solve times are tens to a few hundred ms.

## Architecture
```
web/ (Leaflet UI) -> API Gateway -> Lambda (FastAPI + Mangum, container image)
                                      -> solver/ (CP-SAT, ladder, verifier)
                                      -> DynamoDB (pk=session, sk=version, one immutable plan per item)
```
## How AWS is used
- **AWS SAM CLI**: `template.yaml` defines the Lambda container function, API Gateway routes and DynamoDB table. `sam build` + `sam local start-api` run the API as a real Lambda container locally.
- **Amazon DynamoDB Local** (AWS's emulator): stores every plan version. Immutability is enforced with `attribute_not_exists` conditional writes.
- **Lambda, API Gateway, DynamoDB** are defined in the template and deployable with `sam deploy`. I could not create an AWS account (my card was not accepted), so it is **not deployed** and there is no live URL.

## Run it
```bash
pip install -r requirements.txt
python -m pytest -q                      # 26 tests
uvicorn api.main:app                     # open http://127.0.0.1:8000  (local file store)

# AWS path (needs Docker):
docker run -d --name ddb -p 8000:8000 amazon/dynamodb-local
sam build
sam local start-api --env-vars env.json --port 3000   # open http://127.0.0.1:3000
```

## Honest limits
- **Data is synthetic**: real valley geography, invented crews, sites and outages. Constraints are modeled on discom operations, not taken from a utility.
- The model is **assignment with a per-crew time budget** (one-way travel per site as a conservative proxy), not full route sequencing.
- The baseline is **memoryless**. A from-scratch solve with a moved-crews penalty would be a stronger comparison. Snowline's edge is the hard guarantee (crews outside the radius cannot move) plus the explanation and audit trail.
- If a site stays uncoverable because capacity ran out, widening can't help. The ladder only reacts to newly uncovered sites.
- Not deployed to AWS (see above).

## Layout
`solver/` model, graph, resolve, ladder, plans, DynamoDB store · `api/` FastAPI + Lambda handler · `web/` map UI · `sim/` storm script · `data/` synthetic district · `template.yaml`, `Dockerfile` SAM/Lambda