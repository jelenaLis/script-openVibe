# Component tests

- mi-csp-1-acquisition-test.xml: sham feedback and markers without EEG.
- test_feedback.xml: manual feedback test.
- test_feedback_bias.xml: controlled classifier input and bias test; reads synthetic trained models, writes test data.
- test_generate_synthetic_mi.xml: synthetic source test.
- test_python_runtime.xml: Python runtime check.
- test_mi-csp-4-online_adapt_vidaurre.xml: historical adaptation test.

Test recordings and performance files use signals/tests/. Runtime verification and quantitative bias validation remain pending. Check for redundant epoching in the bias test before running.
