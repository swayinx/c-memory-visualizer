#include <new>
#include <cstddef>

extern "C" {
    void* __wrap_malloc(std::size_t size);
    void __wrap_free(void* ptr);
}

/* Standard global new and delete */
void* operator new(std::size_t size) {
    void* ptr = __wrap_malloc(size);
    if (!ptr) {
        throw std::bad_alloc();
    }
    return ptr;
}

void* operator new[](std::size_t size) {
    void* ptr = __wrap_malloc(size);
    if (!ptr) {
        throw std::bad_alloc();
    }
    return ptr;
}

void operator delete(void* ptr) noexcept {
    __wrap_free(ptr);
}

void operator delete[](void* ptr) noexcept {
    __wrap_free(ptr);
}

/* Sized deallocation (C++14 / C++17) */
void operator delete(void* ptr, std::size_t) noexcept {
    __wrap_free(ptr);
}

void operator delete[](void* ptr, std::size_t) noexcept {
    __wrap_free(ptr);
}

/* Nothrow allocation & deallocation */
void* operator new(std::size_t size, const std::nothrow_t&) noexcept {
    return __wrap_malloc(size);
}

void* operator new[](std::size_t size, const std::nothrow_t&) noexcept {
    return __wrap_malloc(size);
}

void operator delete(void* ptr, const std::nothrow_t&) noexcept {
    __wrap_free(ptr);
}

void operator delete[](void* ptr, const std::nothrow_t&) noexcept {
    __wrap_free(ptr);
}

/* Alignment-aware allocation & deallocation (C++17) */
#if __cplusplus >= 201703L
void* operator new(std::size_t size, std::align_val_t) {
    void* ptr = __wrap_malloc(size);
    if (!ptr) {
        throw std::bad_alloc();
    }
    return ptr;
}

void* operator new[](std::size_t size, std::align_val_t) {
    void* ptr = __wrap_malloc(size);
    if (!ptr) {
        throw std::bad_alloc();
    }
    return ptr;
}

void operator delete(void* ptr, std::align_val_t) noexcept {
    __wrap_free(ptr);
}

void operator delete[](void* ptr, std::align_val_t) noexcept {
    __wrap_free(ptr);
}

void operator delete(void* ptr, std::size_t, std::align_val_t) noexcept {
    __wrap_free(ptr);
}

void operator delete[](void* ptr, std::size_t, std::align_val_t) noexcept {
    __wrap_free(ptr);
}
#endif
