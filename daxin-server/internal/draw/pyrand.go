package draw

// pythonRandom 精确复制 CPython random.Random(intSeed) 的 MT19937 初始化、
// getrandbits(<=32)、randbelow 与 shuffle 行为。这样 local 开奖源与 shared/sim.py
// 的确定性伪随机蓝本逐位一致，三端灰度切换时不会出现同期限号两组号码。
type pythonRandom struct {
	mt    [624]uint32
	index int
}

func newPythonRandom(seed uint64) *pythonRandom {
	key := make([]uint32, 0, 2)
	if seed == 0 {
		key = append(key, 0)
	} else {
		for a := seed; a > 0; a >>= 32 {
			key = append(key, uint32(a&0xffffffff))
		}
	}

	r := &pythonRandom{index: 624}
	r.mt[0] = 19650218
	for i := 1; i < 624; i++ {
		r.mt[i] = 1812433253*(r.mt[i-1]^(r.mt[i-1]>>30)) + uint32(i)
	}

	i, j := 1, 0
	rounds := 624
	if len(key) > rounds {
		rounds = len(key)
	}
	for k := 0; k < rounds; k++ {
		r.mt[i] = (r.mt[i] ^ ((r.mt[i-1] ^ (r.mt[i-1] >> 30)) * 1664525)) + key[j] + uint32(j)
		i++
		j++
		if i >= 624 {
			r.mt[0] = r.mt[623]
			i = 1
		}
		if j >= len(key) {
			j = 0
		}
	}
	for k := 0; k < 623; k++ {
		r.mt[i] = (r.mt[i] ^ ((r.mt[i-1] ^ (r.mt[i-1] >> 30)) * 1566083941)) - uint32(i)
		i++
		if i >= 624 {
			r.mt[0] = r.mt[623]
			i = 1
		}
	}
	r.mt[0] = 0x80000000
	return r
}

func (r *pythonRandom) twist() {
	for i := 0; i < 623; i++ {
		y := (r.mt[i] & 0x80000000) | (r.mt[i+1] & 0x7fffffff)
		r.mt[i] = r.mt[(i+397)%624] ^ (y >> 1)
		if y&1 != 0 {
			r.mt[i] ^= 0x9908b0df
		}
	}
	y := (r.mt[623] & 0x80000000) | (r.mt[0] & 0x7fffffff)
	r.mt[623] = r.mt[396] ^ (y >> 1)
	if y&1 != 0 {
		r.mt[623] ^= 0x9908b0df
	}
	r.index = 0
}

func (r *pythonRandom) uint32() uint32 {
	if r.index >= 624 {
		r.twist()
	}
	y := r.mt[r.index]
	r.index++
	y ^= y >> 11
	y ^= (y << 7) & 0x9d2c5680
	y ^= (y << 15) & 0xefc60000
	y ^= y >> 18
	return y
}

// getrandbits 只实现本项目用到的 k<=32 分支；该分支与 CPython 一致。
func (r *pythonRandom) getrandbits(k uint) uint32 {
	if k == 0 {
		return 0
	}
	if k > 32 {
		panic("pythonRandom.getrandbits: k > 32 not implemented")
	}
	return r.uint32() >> (32 - k)
}

func (r *pythonRandom) randbelow(n int) int {
	if n <= 0 {
		return 0
	}
	k := uint(0)
	for x := n; x > 0; x >>= 1 {
		k++
	}
	for {
		v := int(r.getrandbits(k))
		if v < n {
			return v
		}
	}
}

func (r *pythonRandom) shuffle(nums []int) {
	for i := len(nums) - 1; i > 0; i-- {
		j := r.randbelow(i + 1)
		nums[i], nums[j] = nums[j], nums[i]
	}
}
