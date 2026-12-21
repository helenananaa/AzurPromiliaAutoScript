// Optional, fixed read-only farming projection. Invoked only by the existing
// UnityMain snapshot collector. No object addresses, account or pet IDs on wire.
namespace home_read {
using Obj = void*;
using ClassOf = Obj(*)(Obj);
using NameOf = const char*(*)(Obj);
using Lookup = Obj(*)(Obj,const char*);
using Box = Obj(*)(Obj,Obj);
using Flags = uint32_t(*)(const void*,uint32_t*);

Obj type(const char* ns, const char* name) {
    size_t n=0;
    const void** assemblies=g_api.domain_get_assemblies(g_api.domain_get(), &n);
    if (!assemblies || n>512) return nullptr;
    for (size_t i=0;i<n;++i) {
        auto image=g_api.assembly_get_image(assemblies[i]);
        if (!image) continue;
        auto c=g_api.class_from_name(image, ns, name);
        if (c) return c;
    }
    return nullptr;
}
Obj klass(Obj obj) {
    return obj ? ClassOf(g_api.symbols[SYM_OBJECT_CLASS])(obj) : nullptr;
}
bool is(Obj obj,const char* name) {
    auto c=klass(obj);
    const char* s=c ? NameOf(g_api.symbols[SYM_CLASS_NAME])(c) : nullptr;
    return s && !strcmp(s,name);
}
Obj field(Obj obj,const char* name) {
    if (!obj) return nullptr;
    auto f=Lookup(g_api.symbols[SYM_FIND_FIELD])(klass(obj),name);
    return f ? Box(g_api.symbols[SYM_BOX_FIELD])(f,obj) : nullptr;
}
Obj read(Obj c, Obj obj, const char* name, int32_t* value=nullptr) {
    if (!c) return nullptr;
    auto m=FindMethodInHierarchy(g_api,c,name,value ? 1 : 0);
    uint32_t flags=0;
    if (!m || bool(Flags(g_api.symbols[SYM_METHOD_FLAGS])(m,&flags)&0x10) != !obj)
        return nullptr;
    void* args[]={value};
    return InvokeObject(m,obj,value ? args : nullptr);
}
Obj get(Obj obj, const char* name, int32_t* value=nullptr) {
    return read(klass(obj),obj,name,value);
}
// Project only the selected navigation/cultivation controls. A pivot is not a hit-test.
void addPoint(std::string& out, Obj text, Obj transform) {
    const auto start=out.rfind("{\"name\":");
    if (!transform || start==std::string::npos ||
        (out.find("/pageHomeCrop",start)==std::string::npos &&
#ifdef APAS_NAV_READ
         out.find("/pagePlatformLogin/",start)==std::string::npos &&
         out.find("/pageCommonTip/",start)==std::string::npos &&
         out.find("/pageMainCity/",start)==std::string::npos &&
#endif
         out.find("/pageHomeCenter",start)==std::string::npos &&
         out.find("/PageHomeReapRewards",start)==std::string::npos)) return;
    auto pos=get(transform,"get_position");
    if (!is(pos,"Vector3")) return;
    struct Point { float x,y,z; } pt{};
    memcpy(&pt,g_api.object_unbox(pos),sizeof(pt));
    auto canvas=get(text,"get_canvas");
    auto root=get(canvas,"get_rootCanvas");
    if (root) canvas=root;
    auto cam=get(canvas,"get_worldCamera");
    if (cam) {
        auto method=FindMethodInHierarchy(g_api,klass(cam),"WorldToScreenPoint",1);
        void* args[]={&pt};
        auto projected=InvokeObject(method,cam,args);
        if (!is(projected,"Vector3")) return;
        memcpy(&pt,g_api.object_unbox(projected),sizeof(pt));
        if (!(pt.z>0)) return;
    } else {
        auto mode=get(canvas,"get_renderMode");
        if (!is(mode,"RenderMode") || *static_cast<int*>(g_api.object_unbox(mode))!=0) return;
    }
    if (!(pt.x>=0 && pt.x<1280 && pt.y>0 && pt.y<=720)) return;
    out+=",\"pivot720\":["+std::to_string(int(pt.x))+","+std::to_string(int(720-pt.y))+"]";
}
int64_t number(Obj boxed) {
    if (!boxed) return -1;
    if (is(boxed,"Boolean")) return *static_cast<uint8_t*>(g_api.object_unbox(boxed)) ? 1 : 0;
    if (is(boxed,"Int32") || is(boxed,"HomeCropState") || is(boxed,"WorldMapBuildType")
        || is(boxed,"WorldMapBuildStatusType"))
        return *static_cast<int32_t*>(g_api.object_unbox(boxed));
    if (is(boxed,"UInt32")) return *static_cast<uint32_t*>(g_api.object_unbox(boxed));
    if (is(boxed,"Double")) {
        auto seconds=*static_cast<double*>(g_api.object_unbox(boxed));
        return seconds>=0 && seconds<1e12 ? int64_t(seconds) : -1;
    }
    return -1;
}
int64_t num(Obj obj,const char* key) { return number(field(obj,key)); }
std::string val(int64_t n) { return n<0 ? "null" : std::to_string(n); }
std::string prop(const char* name,int64_t n) {
    return std::string(",\"")+name+"\":"+val(n);
}

// Only the fixed TDHomeSeeds value type is passed unboxed to its own getters.
// The resulting inventory item ID and crop config ID have different domains.
Obj seedProperty(Obj config, const char* name) {
    if (!is(config,"TDHomeSeeds")) return nullptr;
    auto data=g_api.object_unbox(config);
    return data ? read(klass(config),data,name) : nullptr;
}
std::string integers(Obj list) {
    const auto count=number(get(list,"get_Count"));
    if(count<0 || count>16) return "null";
    std::string s="[";
    for(int32_t i=0;i<count;++i) {
        if(i) s+=",";
        s+=val(number(get(list,"get_Item",&i)));
    }
    return s+"]";
}
void seedInfo(std::string& out,Obj config) {
    auto id=number(seedProperty(config,"get_id"));
    if (id<=0) return;
    out+=prop("configId",id)+prop("grade",number(seedProperty(config,"get_cropStar")))
       +prop("cropType",number(seedProperty(config,"get_cropType")))
       +prop("cropItem",number(seedProperty(config,"get_cropID")))
       +",\"size\":"+integers(seedProperty(config,"get_homeItemSize"))
       +",\"allowed\":"+integers(seedProperty(config,"get_fieldType"));
    auto label=seedProperty(config,"get_cropName");
    auto name=is(label,"LangString") ? get(label,"get_value") : nullptr;
    if(is(name,"String")) {
        out+=",\"cropName\":";
        AppendStringObject(out,name,48);
    }
}
std::string items(Obj list, bool bag, Obj table) {
    auto n=number(get(list,"get_Count"));
    if (n<0 || n>256) return "null";
    std::string out="[";
    for(int32_t i=0;i<n;++i) {
        auto item=get(list,"get_Item",&i);
        if (!is(item,bag?"BagItemData":"CommonItem")) return "null";
        auto itemId=num(item,"itemId");
        auto qty=num(item,"itemNum");
        if (itemId<0 || itemId>INT32_MAX || qty<0) return "null";
        int32_t key=int32_t(itemId);
        if (i) out+=",";
        out+="{\"item\":"+val(itemId)+prop("quantity",qty)+prop("type",num(item,"itemType"));
        if (bag) {
            auto valid=number(read(table,nullptr,"IsSeed",&key));
            out+=prop("seed",valid);
            if (valid==1) {
                seedInfo(out,read(table,nullptr,"GetConfigByItemId",&key));
            }
        }
        out+="}";
    }
    return out+"]";
}

// Only stable within this player process. Do not persist building GUIDs.
int slot(uint32_t key) {
    static uint32_t known[512]{};
    static int used=0;
    if (!key) return -1;
    for(int i=0;i<used;++i) if (known[i]==key) return i+1;
    if (used>=512) return -1;
    known[used++]=key;
    return used;
}
int assigned(Obj work,const char* key) {
    Obj value=field(work,key);
    if (!is(value,"UInt64")) return -1;
    return *static_cast<uint64_t*>(g_api.object_unbox(value)) ? 1 : 0;
}
std::string buildings(Obj store,Obj worker,std::string& counts) {
    std::string out="[";
    int total=0;
    for(int32_t kind : {15,19,54,16}) {
        Obj ids=get(store,"GetAllBuildGuidByBuildType",&kind);
        auto n=number(get(ids,"get_Count"));
        counts+=prop(("kind"+std::to_string(kind)).c_str(),n);
        if (n<0 || n+total>384) return "null";
        for(int32_t i=0;i<n;++i) {
            auto key=number(get(ids,"get_Item",&i));
            if (key<=0 || key>INT32_MAX) { counts+=prop("badKey",kind); return "null"; }
            int32_t arg=int32_t(key);
            auto b=get(store,"GetBuildData",&arg);
            if (!is(b,"HomeBuildData") || num(b,"guid")!=key) { counts+=prop("badBuild",kind); return "null"; }
            if (total++) out+=",";
            out+="{\"slot\":"+val(slot(arg))+prop("kind",kind)+prop("config",num(b,"buildId"))
               +prop("status",num(b,"status"))
               +prop("grid",num(b,"gridId"))+prop("block",num(b,"blockId"))
               +prop("field",number(get(b,"IsFieldBuild")))+prop("house",number(get(b,"IsFieldHouseBuild")));
            auto crop=field(b,"crop");
            if (is(crop,"HomeBuildCropData")) {
                out+=prop("worker",number(get(worker,"GetIsAnyHomePetAutoWorkingOnTargetFieldBuild",&arg)));
                out+=",\"crop\":{\"seedId\":"+val(num(crop,"seedId"))
                   +prop("effective",number(get(crop,"GetState")));
                for (auto k: {"state","stateStartTime","finishTime","growTime","preTime",
                             "waterNum","waterMax","isFixed","isPlayerWatering"})
                    out+=prop(k,num(crop,k));
                auto multi=field(crop,"homeBuildCropNxNData");
                auto parent=num(multi,"mainBuildGuid");
                if (num(crop,"seedId")>0) {
                    seedInfo(out,get(crop,"GetSeedTable"));
                    out+=prop("needsWater",number(get(crop,"GetIsNeedWater")))
                       +prop("tree",number(get(crop,"GetIsDnaTree")))
                       +prop("followers",number(get(field(multi,"followedBuildGuidList"),"get_Count")));
                }
                out+=prop("mainSlot",parent>0 ? slot(uint32_t(parent)) : parent)+"}";
            }
            auto work=field(b,"auto");
            if (is(work,"HomeBuildAutoData")) {
                out+=prop("exp",num(work,"HomeExp"))+prop("planter",assigned(work,"plantPetGuid"))
                   +prop("waterer",assigned(work,"waterPetGuid"))+prop("harvester",assigned(work,"harvestPetGuid"))
                   +",\"queue\":"+items(field(work,"seeds"),false,nullptr)
                   +",\"pending\":"+items(field(work,"rewards"),false,nullptr);
            }
            out+="}";
        }
    }
    return out+"]";
}
// Only fixed recipe inputs and their counts. Never export individual item or pet GUIDs.
std::string economy(Obj store, Obj bag) {
    std::string out="{\"level\":"+val(number(get(get(store,"get_LevelModule"),"GetCurHomeLevel")));
    auto dining=get(store,"get_satietyModule");
    int32_t group=1001;
    auto table=get(dining,"GetBuildingByGroupType",&group);
    out+=prop("food",is(table,"HomeBuildSatiety") ? num(table,"foodValue") : -1);
    out+=",\"stock\":[";
    bool ok=true, first=true;
    auto count=[&](int32_t id) {
        auto n=number(get(bag,"getItemNum",&id));
        if (n<0) ok=false;
        if (n<=0) return;
        if (!first) out+=",";
        first=false;
        out+="["+val(id)+","+val(n)+"]";
    };
    for(int i=1;i<=5;i++) {
        for(int j=1;j<=10;j++) count(400000+j*100+i);
        for(int j=1;j<=6;j++) count(1400000+j*100+i);
        count(9002900+i);
    }
    for(int id:{300000,300001,301000,301001,302001,302002,302011,302012,302013,
                302019,302020,302023,302024,302025,302026,303000,303001,303004,
                303007,306000,306002,306004,308000,308003,308009,308010,313001,
                313002,314001,314002,314003,350000,350001,350006,351000,351001,
                353000,353002,353005,353006,353016,360004,360005}) count(id);
    out+="],\"complete\":"+std::string(ok?"true":"false")+",\"tech\":[";
    static auto techClass=type("Lens.Gameplay.UI","TechnologyStore");
    auto tech=read(techClass,nullptr,"GetStore");
    first=true;
    for(int32_t id:{11005,11010,11020,11025,11030,11045,22005,22010,22015,22020,
                    22025,22030,22035,22040,10024,10107,20090,22050,20081,22047}) {
        auto n=number(get(tech,"getCurTechnologyLevelById",&id));
        if (!first) out+=",";
        first=false;
        out+="["+val(id)+","+val(n)+"]";
    }
    out+="],\"stations\":[";
    first=true;
    for(int32_t id:{2,7,8,9,10}) {
        auto ids=get(store,"GetAllBuildGuidByBuildType",&id);
        auto n=number(get(ids,"get_Count"));
        if (n>24) return "null";
        for(int32_t j=0;j<n;j++) {
            auto key=number(get(ids,"get_Item",&j));
            if (key<=0 || key>INT32_MAX) continue;
            int32_t arg=int32_t(key);
            auto b=get(store,"GetBuildData",&arg);
            if (!is(b,"HomeBuildData")) continue;
            if (!first) out+=",";
            first=false;
            out+="["+val(num(b,"buildId"))+","+val(number(get(field(b,"products"),"get_Count")))
                +","+val(assigned(b,"petGuid"))+","+val(num(b,"status"))+"]";
        }
    }
    return out+"]}";
}
void append(std::string& json) {
    // Avoid entering store getters during startup and login.
    if (json.find("/pageMainCity")==std::string::npos &&
        json.find("/pageHome")==std::string::npos &&
        json.find("/pageBag")==std::string::npos) return;
    if (json.find("/loading/")!=std::string::npos) return;
    static Obj stores=type("Lens.Gameplay.UI.Home","HomeStore");
    static Obj world=type("Lens.Gameplay.Modules.Azur","AzurWorld");
    static Obj clock=type("Azur.Gameplay.Core.Misc","TimeUtility");
    static Obj table=type("Azur.Gameplay.Table","TDHomeSeedsTable");
    auto store=read(stores,nullptr,"GetStore");
    auto home=read(world,nullptr,"get_HomeMgr");
    auto bag=read(world,nullptr,"get_BagMgr");
    const auto initialized=number(get(store,"get_IsHomeStoreDatasInit"));
    std::string out=",\"farm\":{\"schema\":1";
    out+=prop("hasStore",is(store,"HomeStore"))+prop("hasBag",is(bag,"BagManager"))
       +prop("inHome",number(get(home,"get_isInHome")))+prop("initialized",initialized)
       +prop("server",number(read(clock,nullptr,"get_NowServer")));
    auto inHome=number(get(home,"get_isInHome"));
    if (is(store,"HomeStore")) {
        out+=prop("buildCount",number(get(get(store,"GetBuildDatas"),"get_Count")));
        out+=prop("plowCount",number(get(store,"GetBuildNumOfPlow")));
        out+=prop("settings",number(get(get(store,"get_cropModule"),"get_homeCropSetting")));
        if (inHome==1)
            out+=prop("sceneFields",number(get(get(get(home,"get_BuildModule"),"GetHomeCropBuildList"),"get_Count")));
        std::string counts;
        auto rows=buildings(store,inHome==1 ? get(home,"get_CropModule") : nullptr,counts);
        out+=counts+",\"buildings\":"+rows;
        if (inHome==1 && is(bag,"BagManager")) out+=",\"economy\":"+economy(store,bag);
    }
    int32_t kind=310;
    out+=",\"bag\":"+items(get(bag,"GetItemListByBgItemType",&kind),true,table)+"}";
    if (out.size()>128*1024) out=",\"farm\":{\"schema\":1,\"truncated\":true}";
    json.pop_back();
    json+=out+"}";
}
}
