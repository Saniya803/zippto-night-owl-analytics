# Verification performed with the supplied dataset

The upgraded implementation was executed against the original seven data files in a local Linux workspace with Python 3.12. The 12 SQL answers independently reconciled across 57 result cells. The pipeline generated 37 aggregate/evidence files, then validated their SHA-256 manifest. The legacy validation passed and the 13 pytest cases passed, including all nine dashboard pages, real widget interaction, combined filters, empty selection, scenario sliders, query chat, synthetic boundaries and the code cells of five refreshed notebooks.

One warning came from an installed pytest plugin's deprecated naming; no test failed. An attempt to launch a real Jupyter TCP kernel in this environment failed because the sandbox disallows the required network operation. The notebook Python cells were instead executed individually in fresh namespaces with chart serialization. Confirm Run All in your own VS Code Jupyter kernel. Notebook 01 was not part of this upgrade and should be run locally.

## Key verified new findings

- 16 stores, 896 store-nights; only SBEN01 is contribution-positive over the observed period (₹636.62).
- Gurugram total loss ₹265,379.95; Hyderabad ₹263,896.17. Together they account for 83.8% of network night loss.
- Restoring ₹25 to the original free arm with unchanged demand still yields a scenario loss of ₹237,663.43. This is an accounting sensitivity, not an estimated policy effect.
- Pausing the two largest-loss cities and restoring the fee with a 15% reduction in original free-arm demand yields +₹57,904.52 if 100% of paused fixed costs are avoided, versus −₹199,695.48 if only 75% avoided. No paused demand is transferred.
- Seven-day repeat 32.89% of 8,793 fully observable adopters; 14-day 54.86%; 28-day 78.80%. Selection into night usage prevents a causal interpretation of group retention differences.
- The forecast of 14,152 orders over the four weeks after the dataset ends implies a scenario loss of ₹341,061.37 at unchanged economics and network, not observed realized performance.
- 15,602 retained delivered records would change night/day classification if literal clocks were read without timezone correction; 171 would change launch inclusion.
- Common 10-minute threshold: 66.58% day versus 28.35% night, despite official promise-relative on-time rates of 66.58% versus 80.31%. The promises differ.
- ITT effect: +0.09658 night orders per assigned user, −₹12.47739 variable contribution per assigned user. Scaling the latter to 21,098 treated users gives an estimated −₹263,247.90 (not a realized accounting ledger).

No cloud deployment or public GitHub Actions run has been verified. Do not claim the live app is tested until opening it without login and exercising the public filters. Run your own installation and verification commands before committing.
