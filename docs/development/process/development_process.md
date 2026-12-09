Initial:

```bash
make setup                                    # Mac: venv + dev tools
make models                                   # download weights
make test                                     # 21 tests, no hardware needed
git add -A && git commit -m "initial" && git push

make deploy-dry                               # check the filter
make deploy                                   # rsync to the Pi
make bootstrap-pi                             # one-time: setup on the Pi
make run-pi                                   # cross-check
```

Regular:

### Mac loop
1. Write a test under tests/test_*.py
2. See it fail via *make test*
3. Implement code under src/edge
4. Pass the tests via *make test && make lint*

### Pi loop
1. Check the filter via *make deploy-dry*
2. Deploy via *make deploy*
3. Run the tests via *make test-pi*
4. Test live via *make pipeline*

```bash
# change code on the Mac, in VS Code
make test        # fast, local
make deploy      # tests and syncs
make run-pi      # verify on real hardware
git push
```
