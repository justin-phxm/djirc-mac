#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>
typedef struct __IOHIDUserDevice *Ref;
typedef Ref (*Create)(CFAllocatorRef, CFDictionaryRef);
typedef Ref (*CreateOpt)(CFAllocatorRef, CFDictionaryRef, uint32_t);
static const uint8_t D[] = {
 0x05,0x01,0x09,0x05,0xA1,0x01,0x09,0x01,0xA1,0x00,0x09,0x30,0x09,0x31,0x09,0x32,
 0x09,0x35,0x16,0x00,0x80,0x26,0xFF,0x7F,0x75,0x10,0x95,0x04,0x81,0x02,0xC0,
 0x05,0x09,0x19,0x01,0x29,0x08,0x15,0x00,0x25,0x01,0x75,0x01,0x95,0x08,0x81,0x02,0xC0};
static void N(CFMutableDictionaryRef d, const char *k, int v){
 CFNumberRef n=CFNumberCreate(NULL,kCFNumberIntType,&v);
 CFStringRef s=CFStringCreateWithCString(NULL,k,kCFStringEncodingUTF8);
 CFDictionarySetValue(d,s,n);CFRelease(n);CFRelease(s);}
static CFMutableDictionaryRef props(int extra){
 CFMutableDictionaryRef d=CFDictionaryCreateMutable(NULL,0,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
 N(d,"VendorID",0x2CA3);N(d,"ProductID",0x1020);
 N(d,"PrimaryUsagePage",1);N(d,"PrimaryUsage",5);
 CFDictionarySetValue(d,CFSTR("Product"),CFSTR("djirc test"));
 CFDataRef dd=CFDataCreate(NULL,D,sizeof D);
 CFDictionarySetValue(d,CFSTR("ReportDescriptor"),dd);
 if(extra){CFDictionarySetValue(d,CFSTR("Manufacturer"),CFSTR("djirc"));
  CFDictionarySetValue(d,CFSTR("SerialNumber"),CFSTR("0001"));
  CFDictionarySetValue(d,CFSTR("PhysicalDeviceUniqueID"),CFSTR("djirc-0001"));
  N(d,"VersionNumber",1);N(d,"LocationID",0x99000000);
  N(d,"RequestTimeout",5000);}
 return d;}
int main(void){
 void*k=dlopen("/System/Library/Frameworks/IOKit.framework/IOKit",RTLD_LAZY);
 Create c=(Create)dlsym(k,"IOHIDUserDeviceCreate");
 CreateOpt co=(CreateOpt)dlsym(k,"IOHIDUserDeviceCreateWithOptions");
 Create cp=(Create)dlsym(k,"IOHIDUserDeviceCreateWithProperties");
 printf("uid=%d\n",geteuid());
 printf("  Create              (props base)      -> %s\n", c(kCFAllocatorDefault,props(0))?"OK":"NULL");
 printf("  Create              (props complete)  -> %s\n", c(kCFAllocatorDefault,props(1))?"OK":"NULL");
 printf("  CreateWithOptions   opt=0             -> %s\n", co(kCFAllocatorDefault,props(1),0)?"OK":"NULL");
 printf("  CreateWithOptions   opt=1             -> %s\n", co(kCFAllocatorDefault,props(1),1)?"OK":"NULL");
 printf("  CreateWithProperties                  -> %s\n", cp(kCFAllocatorDefault,props(1))?"OK":"NULL");
 return 0;}
