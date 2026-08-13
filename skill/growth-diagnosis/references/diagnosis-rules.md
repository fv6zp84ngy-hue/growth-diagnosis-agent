# Diagnosis rules reference

The funnel stages are delivery, engagement, landing, commerce, payment, refund/fulfillment and economics. Rules produce candidates; the program scores them with business impact, causal leverage, evidence strength, controllability and urgency. Stable requires score >=70, gap >=8 and evidence >=60; otherwise use provisional or insufficient evidence.

Anomalies require sample, magnitude and robust gates. Small samples are observations only. CPA decomposition uses the log identity when positive values exist; CM3 waterfall returns null when required costs are missing. The experiment score is fixed at 35/25/15/10/10/5 for CM3 impact, evidence confidence, speed, cost efficiency, reversibility and learning value.
