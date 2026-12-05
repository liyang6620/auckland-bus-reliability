# ADR 0003: Primary reliability metrics and coverage

- Status: Accepted at Checkpoint A; amended during M1 validation on 2026-11-16
- Date: 2026-11-15
- Scope: Metric definitions before M1; no pipeline implementation

## Context

The supervised M0 sample completed 120/120 one-minute snapshots. Trip Updates supplied
arrival delay/time on 94.56% of the stop updates they included, but included delay
events for only 24.08% of all planned stops for the matched trip updates. First-stop
departure delay covered only 13.50% of matched trip updates.

Polling every 30 seconds does not change the contents of a single feed snapshot. A
counterfactual downsample measured 61.00% two-hour unique stop-event capture at 120
seconds and 61.87% at 60 seconds. Assuming diminishing returns, 30 seconds is bounded
at about 62.75%, while expected AWS cost rises from about US$0.40 to US$0.79/month.

Static-GTFS testing found no missing planned stop bracketed by observed stops in any of
the 120 snapshots. The feed's observed sequences were contiguous, so adjacent-stop
interpolation adds no coverage without unsafe leading/trailing extrapolation.

## Decision

The public primary metrics are:

1. **Observed stop-arrival delay:** inferred actual arrival minus scheduled arrival for
   each accepted route/direction/trip/stop event. Aggregate with median, p90, delay
   distribution, eligible count, observed count, and coverage.
2. **Observed headway:** elapsed time between consecutive accepted arrivals for the
   same route, direction, and stop. For high-frequency service, report median/p90
   headway deviation, excess wait time, bunching, sample size, and coverage.

An arrival enters the primary metric only when its `arrival.time` is no later than the
feed header timestamp. A later sequence can prove that the vehicle passed an earlier
stop, but its retained value is still the last pre-stop prediction rather than a
measured arrival. Sequence-confirmed rows remain medium-confidence silver diagnostics
and coverage evidence; they do not enter delay, headway, punctuality, or gold metric
numerators.

A subsequent aggregate-only 60-minute validation measured 16,163 strict confirmations
among 20,075 seen arrival+delay events (80.51%) and 60.66% coverage of its explicitly
defined scheduled-window universe. The one-hour missing share was 24.39%, not the
earlier approximate 38% from a different two-hour capture denominator. Complete
service-day measurement remains mandatory before public coverage claims.

First-stop departure delay and AT's official first/final-stop punctuality definition
remain secondary benchmarks. They are not the headline network KPI.

Every route/stop/time-period output must contain:

- eligible scheduled events;
- accepted observed events and coverage percentage;
- sample size, inference source, and confidence;
- an “insufficient observed data” state when coverage or sample thresholds fail.

No unobserved event may be silently filled. Same-trip interpolation is allowed only for
a planned stop bracketed by two accepted observed stops and must be labelled inferred;
M0 found zero such cases. Leading/trailing extrapolation remains excluded from primary
metrics.

Collection remains every 60 seconds. A change to 30 seconds requires new full-day AWS
evidence, a revised cost gate, and project-manager approval.

## Consequences

- The product answers “what delay/headway was observed, and for what fraction of
  service?” instead of implying complete network punctuality.
- Coverage is a first-class gold metric and website field, not a methods-page footnote.
- First-stop departure can still support diagnostics where coverage is sufficient.
- Vehicle Positions support geometry and validation; position-only vehicles do not
  enter trip reliability metrics.
