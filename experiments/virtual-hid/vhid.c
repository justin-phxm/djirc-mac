// Prova: si puo' creare un gamepad HID virtuale con IOHIDUserDevice,
// senza entitlement, su macOS 26?
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>

typedef struct __IOHIDUserDevice *IOHIDUserDeviceRef;
typedef IOHIDUserDeviceRef (*CreateFn)(CFAllocatorRef, CFDictionaryRef);
typedef int (*HandleReportFn)(IOHIDUserDeviceRef, uint8_t *, CFIndex);

static const uint8_t kDescriptor[] = {
    0x05,0x01, 0x09,0x05, 0xA1,0x01,           // Generic Desktop, Gamepad, Collection
    0x09,0x01, 0xA1,0x00,                       //   Pointer, Physical collection
    0x09,0x30, 0x09,0x31, 0x09,0x32, 0x09,0x35, //     X Y Z Rz
    0x16,0x00,0x80, 0x26,0xFF,0x7F,             //     logical -32768..32767
    0x75,0x10, 0x95,0x04, 0x81,0x02,            //     4 x 16 bit input
    0xC0,                                       //   end
    0x05,0x09, 0x19,0x01, 0x29,0x08,            //   Buttons 1..8
    0x15,0x00, 0x25,0x01, 0x75,0x01, 0x95,0x08,
    0x81,0x02,
    0xC0                                        // end
};

static void setNum(CFMutableDictionaryRef d, const char *k, int v) {
    CFNumberRef n = CFNumberCreate(NULL, kCFNumberIntType, &v);
    CFStringRef key = CFStringCreateWithCString(NULL, k, kCFStringEncodingUTF8);
    CFDictionarySetValue(d, key, n);
    CFRelease(n); CFRelease(key);
}

int main(void) {
    void *iokit = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_LAZY);
    CreateFn create = (CreateFn)dlsym(iokit, "IOHIDUserDeviceCreate");
    HandleReportFn report = (HandleReportFn)dlsym(iokit, "IOHIDUserDeviceHandleReport");
    if (!create) { printf("simbolo assente\n"); return 1; }

    CFMutableDictionaryRef props = CFDictionaryCreateMutable(
        NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    setNum(props, "VendorID", 0x2CA3);
    setNum(props, "ProductID", 0x1020);
    setNum(props, "PrimaryUsagePage", 0x01);
    setNum(props, "PrimaryUsage", 0x05);
    CFDictionarySetValue(props, CFSTR("Product"), CFSTR("djirc virtual gamepad"));
    CFDataRef desc = CFDataCreate(NULL, kDescriptor, sizeof kDescriptor);
    CFDictionarySetValue(props, CFSTR("ReportDescriptor"), desc);

    printf("uid=%d euid=%d\n", getuid(), geteuid());
    IOHIDUserDeviceRef dev = create(kCFAllocatorDefault, props);
    if (!dev) {
        printf("RISULTATO: IOHIDUserDeviceCreate ha restituito NULL (rifiutato)\n");
        return 2;
    }
    printf("RISULTATO: dispositivo virtuale CREATO (%p)\n", (void *)dev);

    // manda un report cosi' si vede se il sistema lo accetta
    uint8_t rep[9] = {0};
    int16_t *ax = (int16_t *)rep;
    ax[0] = 16000; ax[1] = -16000; rep[8] = 0x03;
    int r = report ? report(dev, rep, sizeof rep) : -1;
    printf("HandleReport: %d (0 = accettato)\n", r);

    printf("resto vivo 20 secondi, controlla con hidutil...\n");
    fflush(stdout);
    sleep(20);
    return 0;
}
