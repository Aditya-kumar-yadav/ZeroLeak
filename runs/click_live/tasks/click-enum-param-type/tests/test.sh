#!/bin/bash
mkdir -p /logs/verifier
python3 /tests/grade.py || echo 0.0 > /logs/verifier/reward.txt
