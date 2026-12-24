package com.planirovanie.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.planirovanie.entity.*;
import java.util.List;
import java.util.Map;

/** JSON transfer objects matching the front-end ST shape exactly. */
public final class Dtos {
    private Dtos() {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class ParamsDto {
        public String name;
        public String start;
        public Integer sprintDays;
        public Double focus;
        public String today;
        public String goal;
        public Integer sprints;
        public String stageRoles;
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class MeetingRec {
        public Integer sprint;
        public String url;
    }

    /** One ritual room. The map key in {@link StateDto#meetings} is the ritual id. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class MeetingRoom {
        public String provider;
        public String url;
        public String host;
        public List<MeetingRec> rec;
        public Boolean allowRec;
        public Boolean recShare;
        public Boolean wait;
        public Boolean needHost;
        public Boolean webinar;
        public Boolean passGuests;
        public String pass;
        public Boolean transcribeOn;
        public Boolean protocolOn;
        public String recDest;
        public String transcriptFile;
        public String protocolFile;
        public String agendaMode;
        public List<String> agenda;
        public com.fasterxml.jackson.databind.JsonNode schedule;
        public com.fasterxml.jackson.databind.JsonNode protocol;
        public com.fasterxml.jackson.databind.JsonNode chat;
        public com.fasterxml.jackson.databind.JsonNode polls;
    }

    /** Saved or instant room of the conferences section. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class ConfRoomDto {
        public String id;
        public String title;
        public String mode;
        public String host;
        public Integer sprint;
        public Boolean allowRec;
        public Boolean recShare;
        public Boolean wait;
        public Boolean needHost;
        public Boolean webinar;
        public Boolean passGuests;
        public String pass;
        public Boolean transcribeOn;
        public Boolean protocolOn;
        public String recDest;
        public String transcriptFile;
        public String protocolFile;
        public String agendaMode;
        public List<String> agenda;
        public com.fasterxml.jackson.databind.JsonNode schedule;
        public com.fasterxml.jackson.databind.JsonNode protocol;
        public com.fasterxml.jackson.databind.JsonNode chat;
        public com.fasterxml.jackson.databind.JsonNode polls;
        public com.fasterxml.jackson.databind.JsonNode agendaDone;
        public com.fasterxml.jackson.databind.JsonNode actions;
        public com.fasterxml.jackson.databind.JsonNode joins;
        public Integer guestHours;
        public Long guestUntil;
        public Long exp;
        public List<MeetingRec> rec;
    }

    /** How the team enters an in-app room: devices, zoom and background. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class MeetPrefs {
        public Boolean micOn;
        public Boolean camOn;
        public Boolean mirror;
        public Boolean noise;
        public Boolean lowCpu;
        public Boolean e2ee;
        public String e2eeKey;
        public String camId;
        public String micId;
        public String spkId;
        public Integer zoom;
        public String bg;
        public String recDest;
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class BudgetDto {
        public Double rate;
        public Double total;
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class StateDto {
        public ParamsDto params;
        public List<Dod> dod;
        public List<DorItem> dorItems;
        public List<ScopeLog> scopeLog;
        public List<TeamMember> team;
        public List<Task> tasks;
        public List<Release> releases;
        public List<Milestone> milestones;
        @JsonProperty("techDebt") public List<TechDebt> techDebt;
        public List<Risk> risks;
        public List<Bug> bugs;
        public List<Holiday> calendar;
        public List<Retro> retro;
        public List<Mood> mood;
        public List<Skill> skills;
        public List<AgileMaturity> agile;
        public List<SprintGoal> sprintGoals;
        public List<Wsjf> wsjf;
        public List<Kudos> kudos;
        public List<Experiment> experiments;
        public List<RadarAxis> radar;
        public List<Rice> rice;
        public List<MoscowItem> moscow;
        public List<Faq> faq;
        public List<Grooming> grooming;
        public List<Demo> demo;
        public List<SprintReview> reviews;
        public Map<String, MeetingRoom> meetings;
        public List<ConfRoomDto> rooms;
        public MeetPrefs meetPrefs;
        public List<Daily> daily;
        public List<Vacation> vacation;
        public List<Birthday> birthdays;
        public List<Dependency> deps;
        public List<Okr> okr;
        public List<ChangeRequest> changeRequests;
        public List<Issue> issues;
        public List<Stakeholder> stakeholders;
        public List<Decision> decisions;
        public List<Impediment> impediments;
        public List<Lesson> lessons;
        public List<Raci> raci;
        public List<StoryMapItem> storyMap;
        public List<PokerRound> poker;
        public List<PortfolioProject> portfolio;
        public List<WikiSpace> wikiSpaces;
        public List<WikiPage> wikiPages;
        public List<TeamHealth> teamHealth;
        public List<Deployment> deployments;
        public List<Incident> incidents;
        public List<IshikawaCat> ishikawaCats;
        public List<IshikawaCause> ishikawa;
        public List<Board> boards;
        public com.fasterxml.jackson.databind.JsonNode board;
        public com.fasterxml.jackson.databind.JsonNode roomBoards;
        public BudgetDto budget;
        public Integer ttmTarget;
    }

    /** PUT body is {"state": {...}, "baseVersion": N} — baseVersion enables optimistic concurrency. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class StateEnvelope {
        public StateDto state;
        public Long baseVersion;
    }

    public static class StateResponse {
        public long version;
        public StateDto state;
        public String updatedAt;
        public StateResponse(long version, StateDto state, String updatedAt) {
            this.version = version; this.state = state; this.updatedAt = updatedAt;
        }
    }

    public static class PutResponse {
        public long version;
        public String updatedAt;
        public PutResponse(long version, String updatedAt) {
            this.version = version; this.updatedAt = updatedAt;
        }
    }
}
