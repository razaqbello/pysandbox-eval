from solution import add
def test_positive(): assert add(2,3)==5
def test_zero_boundary(): assert add(0,0)==0
def test_negative(): assert add(-1,1)==0
def test_large(): assert add(10**12,1)==10**12+1
