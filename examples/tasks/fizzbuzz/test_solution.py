from solution import fizzbuzz
def test_plain(): assert fizzbuzz(1)=="1"
def test_fizz(): assert fizzbuzz(3)=="Fizz"
def test_buzz(): assert fizzbuzz(5)=="Buzz"
def test_fizzbuzz_boundary_15(): assert fizzbuzz(15)=="FizzBuzz"
def test_zero(): assert fizzbuzz(0)=="FizzBuzz"
