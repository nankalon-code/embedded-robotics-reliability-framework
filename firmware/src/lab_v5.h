// Included inside the firmware namespace. USB writes stay outside guardLock.
void checkReceiver(int64_t now) {
    if (receiver.poll(now)) {
        Frame f{};
        f.id = trialId;
        f.seq = sequence;
        f.due = receiver.limit;
        f.detected = now;
        f.alarm = receiver.cause;
        enqueueLocked(f);
    }
}

void commandTrial(int id) {
    if (!monitorReady || !ready) { Serial.println("ERROR setup"); return; }
    int64_t due = esp_timer_get_time() + period;
    portENTER_CRITICAL(&guardLock);
    trialId = id;
    sequence = 0;
    overflow = false;
    receiver.start(due - period);
    receiver.deadline = due + period;
    portEXIT_CRITICAL(&guardLock);
    for (int i=0; i<40; ++i, due+=period) {
        while (esp_timer_get_time() < due) delay(1);
        if (!Serial) break;
        const bool inject = i == 12;
        if (id == 6 && inject) delay(310);
        if (id == 7 && i >= 10 && i < 16) {
            xTaskNotify(worker, 35, eSetValueWithOverwrite);
            if (!ulTaskNotifyTake(pdTRUE,pdMS_TO_TICKS(150))) {
                Serial.println("ERROR worker");
                break;
            }
        }
        const bool request = Serial.peek() == 'A' && Serial.read() == 'A';
        portENTER_CRITICAL(&guardLock);
        const int64_t now = esp_timer_get_time();
        checkReceiver(now);
        int64_t issued = due;
        if (inject && id==1) issued -= period;
        if (inject && id==2) issued -= 2*period;
        if (inject && id==3) issued = now + 50000;
        if (inject && id==4) issued -= 300000;
        if (id==5 && i>=12 && i<=17) issued = 0;
        const int result = receiver.update(now,issued,request);
        Frame f{};
        f.id=id; f.seq=i; f.due=due; f.start=issued; f.finish=now;
        f.warning=result; f.late=receiver.armed; f.closed=receiver.moving;
        f.healthy=receiver.good; f.monitor=request; f.inference=receiver.last;
        f.command=true;
        if (!overflow) enqueueLocked(f);
        const bool failed=overflow;
        sequence=i+1;
        receiver.deadline=due+2*period;
        if (failed || i==39) receiver = v5::Receiver{};
        portEXIT_CRITICAL(&guardLock);
        if (failed) { Serial.println("ERROR overflow"); break; }
    }
    portENTER_CRITICAL(&guardLock);
    receiver = v5::Receiver{};
    portEXIT_CRITICAL(&guardLock);
}
