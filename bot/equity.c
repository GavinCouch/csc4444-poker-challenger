/* C99 Monte Carlo kernel. Cards 0..51 are suit * 13 + rank (deuce = 0).
   A larger unsigned score wins. Category, primary ranks and kickers occupy
   separate fields, so suits never break ties. */
#include <stdint.h>
#include <string.h>

#define MAX_OPPONENTS 19
#define CATEGORY(n) ((unsigned)(n) << 26)

static unsigned best(unsigned ranks, int count) {
    unsigned result = 0;
    while (ranks && count-- > 0) {
        unsigned bit = 1u << (31 - __builtin_clz(ranks));
        result |= bit;
        ranks ^= bit;
    }
    return result;
}

static unsigned straight(unsigned mask) {
    unsigned runs = mask & (mask >> 1) & (mask >> 2) & (mask >> 3) & (mask >> 4);
    if (runs) return best(runs, 1) << 4;
    return (mask & 0x100fu) == 0x100fu ? 8u : 0u;  /* wheel */
}

unsigned hand_rank(const int *board, int nboard, int a, int b) {
    unsigned ranks = 0, pair = 0, trip = 0, quad = 0, suits[4] = {0};
    for (int i = -2; i < nboard; i++) {
        int c = i == -2 ? a : (i == -1 ? b : board[i]);
        unsigned bit = 1u << (c % 13);
        quad |= trip & bit;
        trip |= pair & bit;
        pair |= ranks & bit;
        ranks |= bit;
        suits[c / 13] |= bit;
    }
    unsigned flush = 0;
    for (int s = 0; s < 4; s++)
        if (__builtin_popcount(suits[s]) >= 5) flush = suits[s];
    unsigned high;
    if (flush && (high = straight(flush))) return CATEGORY(8) | high;
    if (quad) return CATEGORY(7) | (quad << 13) | best(ranks ^ quad, 1);
    unsigned trips = best(trip, 1);
    if (trips && (pair ^ trips))
        return CATEGORY(6) | (trips << 13) | best(pair ^ trips, 1);
    if (flush) return CATEGORY(5) | best(flush, 5);
    if ((high = straight(ranks))) return CATEGORY(4) | high;
    if (trips) return CATEGORY(3) | (trips << 13) | best(ranks ^ trips, 2);
    unsigned pairs = best(pair, 2);
    if (pairs && (pairs & (pairs - 1)))
        return CATEGORY(2) | (pairs << 13) | best(ranks ^ pairs, 1);
    if (pairs) return CATEGORY(1) | (pairs << 13) | best(ranks ^ pairs, 3);
    return best(ranks, 5);
}

/* SplitMix64 yields reproducible streams independent of the host's rand(). */
static uint32_t next_random(uint64_t *state) {
    uint64_t z = (*state += UINT64_C(0x9e3779b97f4a7c15));
    z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
    return (uint32_t)((z ^ (z >> 31)) >> 32);
}

static int pick(uint64_t *rng, int size) {
    return (int)(((uint64_t)next_random(rng) * size) >> 32);
}

static int preflop_order(int a, int b) {
    int high = a % 13, low = b % 13;
    if (low > high) { int swap = low; low = high; high = swap; }
    if (low == high) return 510 + 28 * high;
    int gap = high - low;
    return 250 + 22 * high + 10 * low + 37 * (a / 13 == b / 13)
           + (gap <= 4 ? 6 * (5 - gap) : 0);
}

/* Sample pairs without replacement within a deal. Range strength k picks
   the strongest of k random candidates (tenths allow a fractional count).
   Preflop selection is nested inside any postflop selection. Only cards
   public at the opponent's observed action rank their candidate hands. */
static int trials(uint64_t *rng, int tenths) {
    int rest = tenths % 10;
    return tenths / 10 + (rest && pick(rng, 10) < rest);
}

typedef struct { int a, b; } Pair;

static Pair range_pair(const int *deck, int size, const int *board,
                       int pre, int post, int street, uint64_t *rng) {
    Pair chosen = {0, 1};
    unsigned best_post = 0;
    int npost = trials(rng, post);
    for (int i = 0; i < npost; i++) {
        Pair candidate = {0, 1};
        int best_pre = -1;
        int npre = trials(rng, pre);
        for (int j = 0; j < npre; j++) {
            int a = pick(rng, size), b = pick(rng, size - 1);
            if (b >= a) b++;
            int score = npre > 1 ? preflop_order(deck[a], deck[b]) : 0;
            if (score > best_pre) {
                best_pre = score;
                candidate = (Pair){a, b};
            }
        }
        unsigned score = npost > 1 ? hand_rank(board, street, deck[candidate.a], deck[candidate.b]) : 0;
        if (i == 0 || score > best_post) {
            best_post = score;
            chosen = candidate;
        }
    }
    return chosen;
}

double estimate(const int *known_board, int nboard, int a, int b, int opponents,
                const int *pre, const int *post, const int *street,
                int iterations, uint64_t seed) {
    uint64_t known = (UINT64_C(1) << a) | (UINT64_C(1) << b);
    for (int i = 0; i < nboard; i++) known |= UINT64_C(1) << known_board[i];
    int base[52], available = 0;
    for (int i = 0; i < 52; i++) if (!(known & (UINT64_C(1) << i))) base[available++] = i;
    double share = 0;
    for (int it = 0; it < iterations; it++) {
        int deck[52], size = available, board[5], hands[MAX_OPPONENTS][2];
        memcpy(deck, base, size * sizeof(int));
        memcpy(board, known_board, nboard * sizeof(int));
        /* Rotate which seat draws first to distribute shared blocker effects. */
        for (int k = 0; k < opponents; k++) {
            int p = (k + it) % opponents;
            Pair chosen = range_pair(deck, size, board, pre[p], post[p], street[p], &seed);
            hands[p][0] = deck[chosen.a];
            hands[p][1] = deck[chosen.b];
            int hi = chosen.a > chosen.b ? chosen.a : chosen.b;
            int lo = chosen.a > chosen.b ? chosen.b : chosen.a;
            deck[hi] = deck[--size];
            deck[lo] = deck[--size];
        }
        for (int i = nboard; i < 5; i++) {
            int j = pick(&seed, size);
            board[i] = deck[j];
            deck[j] = deck[--size];
        }
        unsigned hero = hand_rank(board, 5, a, b);
        int winners = 1;
        for (int p = 0; p < opponents; p++) {
            unsigned other = hand_rank(board, 5, hands[p][0], hands[p][1]);
            if (other > hero) { winners = 0; break; }
            if (other == hero) winners++;
        }
        if (winners) share += 1.0 / winners;
    }
    return share / iterations;
}
