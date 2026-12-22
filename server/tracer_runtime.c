#include <stddef.h>
#include <sys/resource.h>

#define MAX_VISUALIZER_ALLOCS 256

/* Allocation tracking record */
typedef struct {
    void* addr;
    size_t size;
    int active;
} VisualizerAlloc;

/* Global allocation table and counter */
VisualizerAlloc __visualizer_allocs[MAX_VISUALIZER_ALLOCS];
size_t __visualizer_alloc_count = 0;

/* glibc real symbols provided by GNU ld via -Wl,--wrap=... */
void* __real_malloc(size_t size);
void __real_free(void* ptr);

/* Early constructor enforcing execution limits */
__attribute__((constructor)) void __visualizer_init(void) {
    /* 1. Limit virtual address space to 32MB */
    struct rlimit rl_as;
    rl_as.rlim_cur = 32 * 1024 * 1024;
    rl_as.rlim_max = 32 * 1024 * 1024;
    setrlimit(RLIMIT_AS, &rl_as);

    /* 2. Limit CPU time to 3 seconds */
    struct rlimit rl_cpu;
    rl_cpu.rlim_cur = 3;
    rl_cpu.rlim_max = 3;
    setrlimit(RLIMIT_CPU, &rl_cpu);
}

/* Intercepted malloc */
void* __wrap_malloc(size_t size) {
    void* ptr = __real_malloc(size);
    if (!ptr) {
        return NULL;
    }

    for (size_t i = 0; i < MAX_VISUALIZER_ALLOCS; i++) {
        if (!__visualizer_allocs[i].active) {
            __visualizer_allocs[i].addr = ptr;
            __visualizer_allocs[i].size = size;
            __visualizer_allocs[i].active = 1;
            __visualizer_alloc_count++;
            break;
        }
    }

    return ptr;
}

/* Intercepted free */
void __wrap_free(void* ptr) {
    if (!ptr) {
        return;
    }

    for (size_t i = 0; i < MAX_VISUALIZER_ALLOCS; i++) {
        if (__visualizer_allocs[i].active && __visualizer_allocs[i].addr == ptr) {
            __visualizer_allocs[i].active = 0;
            __visualizer_allocs[i].addr = NULL;
            __visualizer_allocs[i].size = 0;
            if (__visualizer_alloc_count > 0) {
                __visualizer_alloc_count--;
            }
            break;
        }
    }

    __real_free(ptr);
}
