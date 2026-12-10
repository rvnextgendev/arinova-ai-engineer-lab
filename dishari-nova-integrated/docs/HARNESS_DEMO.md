# Engineering harness demo
1. Pull feature/dishari-nova-integrated, activate the existing Python environment and run start.ps1.
2. Open http://127.0.0.1:8795/demo/github. Prepare the listener using a dedicated private demo inbox and fresh calculator target.
3. Create the new Python calculator issue. Select its job in the queue and enable live watch.
4. Review preflight, discovery, evaluation attempts, file changes and actual test logs. Approve only passing work.
5. Once delivered to main, select existing enhancement and create the percentage issue. Review baseline, protected original tests and final validation before delivery.
6. Run python -m unittest discover -s tests -p test_engineering_harness.py -v.
Preflight assumes local Ollama on port 11434 and the existing Docker worker image. Existing projects must have discoverable passing unittest tests. No cost enforcement, immutable test sandbox, durable recovery or automatic PR is claimed. Live integration requires local verification.
